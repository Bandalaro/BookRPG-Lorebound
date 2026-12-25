"""The RPG engine: a streaming tool-use loop that runs the bundled rpg-engine
skill as a Game Master. The model's only tools are the sandboxed file ops, so it
can ONLY play the RPG and manage save files — no general chat, no other actions.

Caller: app.py. Yields ("status"|"delta"|"error", str) events per turn.
"""
from __future__ import annotations
import collections
import contextlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Iterator

from .config import Config, is_custom_endpoint, switch_on, app_mode, turn_mode
from .client import make_client, is_bedrock_claude
from .tools import Sandbox, TOOL_SCHEMAS, patch_row, table_rows
from ..pack import skillpack
from ..ui import fx, hud
from ..memory import leakguard, memory
from ..art import looks
from . import metrics, pipeline, store, engine_native, records
from ..ai import ollama
from ..social import crew
from ..games import diceledger
from ..world import difficulty
from ..ui import whyview
from . import clock, backstop   # backstop: untagged deeds / study moves / body marks (full-test)
from ..world import needs, world
from ..power import practice
from ..social import situation
from ..ai import prompts
from ..items import charsheet, loot
from ..social import merchant, party, trade
from ..world import quests
from ..world import almanac, codex, explore, housing
from ..games import arena, boardgames, tavern_games   # + wave 3 (phase3-wave3-integration.md)
from ..items import cookfish
from ..power import ladder
from ..pack import legacy
from ..social import ghost   # + Phase 4 (phase4-integration.md)
from ..pack import worldpack
from ..memory import referee   # + Phase 5 (phase5-ripple-skillfx-integration.md)
from ..world import ripple
from ..power import skillfx
from ..world import lineage   # + world lineage (lineage-integration.md)
from ..memory import summaries
from ..ai import lowend   # + low-end mode phase B (low-end-phase-AB.md)
from ..memory import guard as cguard   # + content guard v1 (content-guard.md)
from ..ui import expressive   # + low-end expressive pack (low-end-phase-CDE.md)
from ..power import institution, smith   # + the Skill-smith + Institution writer (skill-smith.md)
from ..world import forage   # + forage-finds.md (search / forage finds)
from ..power import rewards   # + reward proportionality A0 (reward-proportionality.md)
from ..power import power   # + power profiles + pools (power-profiles.md)
from ..ai import ollamactl   # + low-end mode phase D (low-end-phase-CDE.md)
from ..power import fusion   # + combinatorial skills phase 2: synergy + fusion (combinatorial-skills.md)
from ..power import learning   # + learning-items.md (learning items, runes, body marks)
from ..power import ascend, evomap, trials   # + ladder + breakthroughs + trials (ladder-breakthroughs-trials.md)
from ..social import karma   # + karma.md (the code-kept moral track)
from ..power import mutations   # + body-mutations.md (mutations, instability, species shift)
from ..social import fame   # + reputation-fame.md (regional fame / infamy by deed)


def party_fact(root) -> str:
    """CODE FACTS: the party lines for the turn being played (party.facts_lines stores a first low-loyalty warning)."""
    return "\n".join(party.facts_lines(root, records._turn_no(engine_native.state_map(root)) + 1))


def ladder_fact(root) -> str:
    """CODE FACTS (skill-ladder.md): the hero's skills with their tags + rank per tag."""
    return "\n".join(ladder.facts_lines(root))


def skillfx_fact(root) -> str:
    """CODE FACTS (skillfx.md): the hero's skill effects / modifiers / unbound hooks, then the ranked skills that still
    have no effect (migration: the compose rules ask for them)."""
    if not store.is_save(root):
        return ""
    lines = skillfx.facts_lines(root) + skillfx.ruling_lines(root)   # + the modifiers that wait for a ruling
    have ={r["skill"] for r in skillfx._skill_rows(root)}
    bare = [s["name"] for s in ladder.skills(root) if s["rank"] > 0 and s["skill"] not in have]
    return "\n".join(lines + ([skillfx.T["facts_none"].replace("{list}", ", ".join(bare))] if bare else []))


def tavern_fact(root) -> str:
    """CODE FACTS (tavern-games.md): only while a game is open (the game list every turn costs tokens; /play
    shows the limits). ponytail: register tavern_games.facts_lines itself if the GM should suggest games."""
    return tavern_games.facts_lines(root) if store.is_save(root) and tavern_games.current(root) else ""


BOARD = "BOARD.md"   # board-games.md: the open chess / checkers game (one at a time), code-owned, JSON after a head


def board_get(camp) -> dict | None:
    p = camp / BOARD
    t = p.read_text(encoding="utf-8") if p.is_file() else ""
    try:
        return json.loads(t[t.index("{"):]) if "{" in t else None
    except ValueError:
        return None


def board_put(camp, g: dict | None) -> None:
    """Store the game dict in BOARD.md (a save doc: it survives save / load / export), None = clear it."""
    p = camp / BOARD
    if g is None:
        p.unlink(missing_ok=True)
    else:
        p.write_text("# BOARD\n\n" + json.dumps(g, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def board_fact(root) -> str:
    """CODE FACTS: one line while a board game is open (so the GM never narrates a different board)."""
    g = board_get(root)
    if not g:
        return ""
    st = boardgames.status(g)
    last = g["moves"][-1] if g["moves"] else "none"
    return pipeline.fill(P3["board_fact"], {"game": g["game"], "npc": g["npc"] or "-", "turn":
                         "hero" if st["turn"] == g["hero"] else g["npc"] or "opponent", "last": last,
                         "stake": str(g["stake"])})


# CODE FACTS providers, in this order after the time line (= rust main's clock::register calls). Set here, not by
# import side effects, so the order never depends on which module was imported first.
clock.FACTS[:] = [needs.facts_lines, practice.fact, world.fact, situation.facts_lines,
                  quests.facts_lines, loot.facts_lines, trade.facts_lines, party_fact,   # + Phase 3 wave 1
                  explore.facts_lines, almanac.facts_lines, codex.facts_lines, housing.facts_lines,   # + wave 2
                  lambda r: ladder_fact(r), lambda r: tavern_fact(r), cookfish.facts_lines,
                  arena.facts_lines, lambda r: board_fact(r), legacy.facts_lines,   # + wave 3
                  ghost.facts_lines,   # + Phase 4
                  lambda r: skillfx_fact(r), ripple.facts_lines,   # + Phase 5
                  rewards.facts_lines,   # + reward proportionality A0
                  forage.facts_lines,   # + forage-finds.md (tries / cap / odds here, picked clean, sets)
                  power.facts_lines,   # + power profiles + pools
                  ascend.facts_lines, trials.facts_lines, trials.foes_facts,   # + ladder-breakthroughs-trials.md
                  lambda r: "\n".join(evomap.facts_lines(r)),   # + evolution-map.md (2 foreshadow lines)
                  learning.facts_lines,   # + learning-items.md
                  karma.facts_lines,   # + karma.md (the felt band, its tilts and open gates)
                  mutations.facts_lines,   # + body-mutations.md (parts + price, instability, a deviation offer)
                  fame.facts_lines]   # + reputation-fame.md (fame / infamy here, who recognises, a rival notice)
# a turn whose player text is a code command's note (/wait /timeskip /sleep /rest /eat /train /identify /repair
# /upgrade /haggle /buy /travel /enter /stash /stable + the housing asks): the time was already spent by code, so that
# turn's commit advances 0 minutes (twin: rust engine::CODE_NOTES)
CODE_NOTES = ("[clock]", "[rest]", "[needs]", "[practice]", "[loot]", "[trade]", "[travel]", "[explore]", "[home]",
              "[games]")
CODE_CMDS = ("/wait", "/timeskip", "/sleep", "/rest", "/eat", "/use", "/train", "/identify", "/repair", "/upgrade", "/haggle",
             "/buy", "/travel", "/enter", "/stash", "/stable",
             "/table", "/resign", "/cook", "/bet", "/chess", "/checkers",   # + wave 3 (code only, no model call)
             "/forage", "/sell")   # + forage-finds.md, trade.sell (ui-merchant-skilltree-design.md)
# phase3-wave3-integration.md: game commands that need one AI ask (a table, species, rivals, a foe, a race card, the
# NPC's board move) -> RPGEngine.game_ask off the UI thread; /arena and /race route their code-only parts there too
GAME_ASKS = ("/play", "/fish", "/contest", "/arena", "/race", "/move", "/ghost",   # + /ghost import (Phase 4)
             "/lineage")   # + /lineage import|letter (lineage-integration.md)
READ_ONLY = ("/why", "/validate", "/doctor", "/search", "/recall", "/graph", "/export", "/verify", "/knows",
             "/quests", "/board", "/party", "/calendar", "/codex", "/roads", "/credits", "/fame", "/status", "/ghost",
             "/audit", "/ripples", "/lineage")   # + Phase 5, + lineage
# phase3-wave2-integration.md: housing commands whose home / staff / upgrade / animal the AI invents first (one JSON
# ask, RPGEngine.home_ask, run off the UI thread); "/home" with no argument is the HOME view, "/home upgrade <what>" asks
HOME_ASKS = ("/rent", "/buyhome", "/hire", "/mount", "/pet", "/home")
WAVE_BUDGET = {"small": 1, "medium": 2, "full": 4}   # lineage-integration.md: model calls per idle wave (crew size)
TIME_CMDS = ("/wait", "/timeskip", "/train", "/sleep", "/travel")   # clock moved: deadlines + rent / wages / income
USAGE = {"/wait": "Usage: /wait <duration>  (e.g. /wait 2 hours)",
         "/timeskip": "Usage: /timeskip <duration>  (e.g. /timeskip 3 days)",
         "/train": "Usage: /train <skill> <duration>  (e.g. /train cooking 2 hours)",
         "/identify": "Usage: /identify <item>  (at a temple / school / market; costs coins)",
         "/repair": "Usage: /repair <item>  (at a smith; costs coins)",
         "/upgrade": "Usage: /upgrade <item>  (at a smith; costs coins x the new level)",
         "/use": "Usage: /use <item>  (a carried consumable with a recorded effect: a meal, a pill, a medicine, a draught)",
         "/haggle": "Usage: /haggle <ware>  (one round with the merchant here who sells it)",
         "/buy": "Usage: /buy <ware> [qty]  (at today's haggled or asking price)",
         "/sell": "Usage: /sell <item> [qty]  (to the merchant here who deals in it, at the code's buy-back price)",
         "/travel": "Usage: /travel <place>  (along known roads: /roads; fast travel only to places you have been)",
         "/enter": "Usage: /enter <room>  (a dungeon room here: its id or name, see CODE FACTS / /roads)",
         "/stash": "Usage: /stash put|take <item> [qty]  (at your home here)",
         "/stable": "Usage: /stable <animal>  (bring a kept animal along, or put the active one away)",
         "/rent": "Usage: /rent <what>  (e.g. /rent a room at the inn)",
         "/buyhome": "Usage: /buyhome <what>  (e.g. /buyhome a house by the river, /buyhome 10 acres of farmland)",
         "/hire": "Usage: /hire <role>  (staff for your home here, e.g. /hire a cook)",
         "/mount": "Usage: /mount <what>  (buy a mount, e.g. /mount a horse; or an owned one's name to ride it)",
         "/pet": "Usage: /pet <what>  (buy a pet, e.g. /pet a hunting dog; or an owned one's name to bring it)",
         "/home": "Usage: /home  (view)  or  /home upgrade <what>  (build at your owned home here)",
         "/play": "Usage: /play <dice|cards|blackjack|baccarat> <bet>  (a table here; then /table)",
         "/table": "Usage: /table [action]  (the open game: hit stand double roll hold play raise fold player banker "
                   "tie, read, cheat)",
         "/chess": "Usage: /chess <npc id> [stake]", "/checkers": "Usage: /checkers <npc id> [stake]",
         "/move": "Usage: /move <move>  (e.g. /move e4, /move c3-d4)", "/resign": "Usage: /resign  (the open board game)",
         "/fish": "Usage: /fish [sea|river|lake]",
         "/cook": "Usage: /cook <recipe> : <item>, <item>...  (carried ingredients)",
         "/forage": "Usage: /forage [herbs|game|salvage|clues|loot] [how]  (search this place; /search = memory)",
         "/contest": "Usage: /contest <carried dish>  (a cooking contest here)",
         "/arena": "Usage: /arena  (view) | /arena seek | /arena book <foe> | /arena yield",
         "/race": "Usage: /race  (view) | /race enter|watch [foot|mount] | /race run",
         "/bet": "Usage: /bet <runner> <stake>  (the open race)",
         "/ghost": "Usage: /ghost  (view)  |  /ghost import <pack>  (a friend's .lbworld: their hero walks this world)",
         "/lineage": "Usage: /lineage  (the runs of this world)  |  /lineage letter <n>  (a what-if hand-back)  |  "
                     "/lineage import <pack>  (another branch of this world meets this one)"}
P3 = memory.APP["phase3"]
# Phase 3 notes for the next turn's CODE FACTS (clamps, refusals, expiries, haggle instructions); _code_prep drains it.
# ponytail: module-level (one campaign per process), lost on restart; persist it in game.db if that ever matters.
P3_NOTES: list[str] = []
CMD_ROLLS: list[dict] = []   # a code command's rolls, shown as [roll N - x] lines after the next narrated turn's scene
CMD_FINDS: list[dict] = []   # /forage finds (forage.fallback): the narrated (code) turn adds the item if its GM did not
# token-cuts.md: the Phase 3 op names each of the last 3 phase3_ops calls committed (the request menu's safety net)
P3_RECENT: collections.deque = collections.deque(maxlen=3)


def menu_must(parts: list[str]) -> list[bool]:
    """The request-menu parts that always stay (token-cuts.md cut 4 safety net): the ops part (first), loot (rewards),
    the skill parts (ladder tags, skillfx), a live arena bout (combat), and any part naming an op used in the last 3
    Phase 3 commits. Twin: rust engine::menu_must."""
    keep = {P3["loot"], ladder.prompt_text(), *(skillfx.prompt_text(w) for w in
                                                 ("invoke", "modifier", "compose", "adjudicate", "upgrade"))}
    arena_head = prompts.get("games/arena-bout").split("{", 1)[0]
    used = sorted(set().union(*P3_RECENT)) if P3_RECENT else []
    pat = re.compile(r"\b(?:" + "|".join(re.escape(u) for u in used) + r")\b") if used else None
    return [i == 0 or p in keep or bool(arena_head and p.startswith(arena_head)) or bool(pat and pat.search(p))
            for i, p in enumerate(parts)]
P3_OPS = ("quest", "loot", "class", "title", "reaction",
          "dungeon", "route", "enter", "clear", "stir", "animal", "limit",   # + wave 2
          "skill_tags", "skill_evolve",   # + skill-ladder.md
          "skill_effect", "skill_upgrade", "skill_use", "skill_reset", "invoke", "modifier",   # + skillfx.md
          "depends",   # + world-ripple.md must-fix 10 (rumours / faction plans / any stored story thing)
          "vice",   # + double-edged-items.md: the hero indulges (the player chose it) -> the hero's dependency
          "deed",   # + reward-proportionality.md: a story deed outside the quest log / dungeons (its reward floor)
          "skill_combo", "skill_fuse", "skill_tag",   # + combinatorial-skills.md phase 2 (fusion.py; skill_tag = re-tag)
          "breakthrough", "trial_start", "trial_stage",   # + ladder-breakthroughs-trials.md (ascend.py, trials.py)
          "foe",   # + class-bestiary-catalogues.md: a monster card present in the scene (trials.foe, catalog.py)
          "forage",   # + forage-finds.md: a seeded find roll here (forage.run)
          "study", "install", "remove", "inscribe",   # + learning-items.md (learning.py)
          "karma",   # + karma.md: a deed's moral weight (karma.add)
          "mutate", "cure_mutation", "stabilise", "mitigate",   # + body-mutations.md (mutations.run; a crisis roll on the dice)
          "renown")   # + reputation-fame.md: a public story deed code can't see (fame.renown)
KEPT = ("quests.md", "party.md", "trade.md",   # mirrors of code-owned tables (LOOT / CLASS / TITLES: loot.guard)
        "explore.md", "almanac.md", "codex.md", "housing.md",
        "skilltags.md", "cookfish.md", "arena.md", "board.md",   # + wave 3 (LEGACY / LEGENDS: legacy.guard)
        "skillfx.md", "ripple.md", "referee.md", "skilllog.md",   # + Phase 5
        "lineage.md", "summaries.md",   # + world lineage (code-owned ledger + cluster summaries)
        "rewards.md",   # + reward-proportionality.md (deeds + their floors)
        "forage.md",   # + forage-finds.md (tries per place, set pieces)
        "ascend.md", "trials.md", "foes.md",   # + ladder-breakthroughs-trials.md (realms, trials, foes present)
        "institutions.md",   # + skill-smith.md (the Institution writer's records)
        "learning.md",   # + learning-items.md (learning items, runes, body marks)
        "karma.md",   # + karma.md (the moral ledger)
        "mutations.md",   # + body-mutations.md (the body ledger + instability)
        "fame.md",   # + reputation-fame.md (deeds as news, rivals, regions)
        "power.md")   # + migration-0-11.md (the stamped power profile)
# skillfx.md must-fix 4: roll bonuses that arrive with the scene's change requests (an invoke with no rolled check,
# an adjudicated `roll` mod) wait for the next turn's first hero check, inside loot bonus_cap ({n, source}).
# RIPPLE_SUBJ: this commit's skill-use subjects Records never sees (ripple.on_commit). ponytail: process memory.
ROLL_MODS: list[dict] = []
RIPPLE_SUBJ: list[str] = []
SKILL_EVENTS: list[dict] = []   # this commit's invokes / skill uses (SKILLLOG.md rows + the Referee's skill audit)
LADDER_ASK = [False]   # a skill ranked up last commit: the next request menu carries the tag / evolve rules
# feedback-fx.md: code events for the classic FX overlay (feedbackfx.trigger dicts); app.py drains it after a turn /
# a code command. ponytail: module-level like P3_NOTES (one campaign per process).
FX_EVENTS: list[dict] = []


def road_cap(camp) -> int:
    """explore.travel / stir capability: the hero's best ladder rank on the road tags (explore.json skills.travel spot
    / track: perceive, track) + 1 when a companion or the pet keeps watch (dungeons-travel.md must-fix 7,
    skill-ladder.md)."""
    S = explore.D["skills"]["travel"]
    best = max(ladder.level(camp, S[k])["rank"] for k in ("spot", "track"))
    return best + int(party.watch(camp) or housing.pet_perk(camp)["watch"])


def travel_speed(camp) -> int:
    """The hero's road pace (/travel and the travel-time floor): the mount's speed_pct over the navigate skill's
    efficiency (skill-ladder.md). Twin: rust engine::travel_speed."""
    eff = ladder.efficiency(camp, explore.D["skills"]["travel"]["efficiency"])
    return housing.travel_mod(camp)["speed_pct"] * 100 // (100 - eff)


def _best_rarity(camp, names: list[str]) -> tuple[str, str]:
    """(name, rarity) of the rarest item among `names` that loot has on record (else the first one, common)."""
    rows, order = loot.loot_rows(camp), list(loot.RAR)
    got = [(order.index(rows[n.lower()]["rarity"]) if n.lower() in rows else 0, -i, n) for i, n in enumerate(names)]
    r, _i, n = max(got)
    return n, order[r]


def fx_rank(camp, c0) -> None:
    """feedback-fx.md level_up: the hero's class rank rose since `c0` (loot.class_of before the practice write)."""
    c1 = loot.class_of(camp) if c0 else None
    if c1 and c1["rank"] > c0["rank"]:
        FX_EVENTS.append({"event": "level_up", "archetype": c1["archetype"], "rank": c1["name"]})


def _key(c) -> str:
    return json.dumps(c, ensure_ascii=False, sort_keys=True)


def _gives(c) -> bool:
    """A request that hands the hero an item: a loot add (not an uncurse) or an item op with qty > 0 (an equip /
    removal is not). The GM turned a /forage find into an item itself (no CMD_FINDS fallback). Twin: rust engine::gives."""
    if not isinstance(c, dict):
        return False
    q = str(c.get("qty", "")).strip().lstrip("+")
    return (c.get("op") == "loot" and c.get("act") != "uncurse") or (c.get("op") == "item" and q.isdigit() and int(q) > 0)


BT_SHOWN: set = set()   # (campaign, realm) whose breakthrough risk preview the player has seen this session


def p3_guard(changes: list) -> list[list]:
    """Requests that write a Phase 3 file directly (code keeps them) -> Records' rejected [[request json, why]]."""
    out = loot.guard(changes) + legacy.guard(changes) + ghost.guard(changes) + ascend.guard(changes)
    for c in changes or []:
        f = str(c.get("file") or "").replace("\\", "/").strip().lstrip("/") if isinstance(c, dict) else ""
        if f.lower() in KEPT:
            out.append([_key(c), f"{f} is kept by code: propose quest / party / trade changes, the app stores them"])
    return out


def _skill_rank(camp, sk: str, rank) -> int:
    """The request's rank, else the hero's current rank of the skill."""
    if isinstance(rank, int) and not isinstance(rank, bool):
        return rank
    sid = practice.normalize_skill(sk, [])[0]
    return next((s["rank"] for s in ladder.skills(camp) if s["skill"] == sid), 0)


def _cursor(camp) -> int:
    c = str(engine_native.state_map(camp).get("rng_cursor") or "")
    return int(c) if c.isascii() and c.isdigit() and len(c) <= 7 else 0


def _skill_op(camp, c: dict, p: dict, rolls, cursor, outs, step: int = 0) -> tuple[dict, int | None]:
    """skillfx.md must-fix 3-4, 7, 9: one skill request -> its module result (+ the dice cursor after any re-roll).
    skill_use's Records ops are guarded like the AI's own (its SKILLFX.md rows are module output); its other systems'
    ops go back through phase3_ops when a module owns them (quest, loot, reaction ...), else a story-only note; roll
    bonuses wait in ROLL_MODS, a re-roll re-runs this turn's first hero roll that went badly; ripple subjects ->
    RIPPLE_SUBJ. invoke {skill, check (index of this turn's rolls), reason}: a rolled check is re-rolled now (dice
    ledger via `rolls`), else +1 waits for the next hero check."""
    op, sk = c["op"], str(c.get("skill") or "")

    def reroll(o: dict, i: int, skill: str, reason: str) -> dict:
        """skill = '' : an adjudicated re-roll (the use is already paid): the same check, the next dice."""
        nonlocal cursor
        cur, seed = cursor if cursor is not None else _cursor(camp), diceledger.seed_of(camp)
        if skill:
            r = skillfx.invoke(camp, skill, reason, o, seed, cur, "")
        else:
            got = pipeline.roll_checks({"checks": [o]}, seed, cur)
            r = {"rolls": got, "cursor": cur + pipeline.drawn(got), "note": f"{reason} -> {got[0]['degree']}"}
        if "error" not in r and r["rolls"]:
            if rolls is not None:   # the ledger keeps both rolls (outs stays as rolled: the turn's ledger replays it)
                rolls.append((cur, r["rolls"][0], r["cursor"]))
            cursor = r["cursor"]
        return r

    if op == "skill_effect":
        return skillfx.define(camp, sk, p, _skill_rank(camp, sk, c.get("rank"))), cursor
    if op == "skill_upgrade":
        return skillfx.upgrade(camp, sk, p, _skill_rank(camp, sk, c.get("rank"))), cursor
    if op == "modifier":
        return skillfx.define_modifier(camp, dict(p, op=c.get("op_kind")), c.get("rank", 1)), cursor
    if op == "skill_reset":
        return {"ops": skillfx.reset_resources(camp, str(c.get("event") or ""))}, cursor
    pre = bool(c.get("_pre"))   # a plan skill act: its dice part ran before the roll (RPGEngine._skill_acts)
    if op == "invoke":
        i = c.get("check")
        ok = not pre and isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(outs or [])
        why = str(c.get("reason") or "")
        if ok:
            r = reroll(outs[i], i, sk, why)
        else:
            r = skillfx.invoke(camp, sk, why, {}, 0, 0, "")
            if "error" not in r and not pre:
                ROLL_MODS.append({"n": r["bonus"], "source": r["source"]})
                r["note"] += "; " + skillfx.T["no_check"].replace("{check}", str(i))
        if "error" not in r:
            SKILL_EVENTS.append({"kind": "invoke", "skill": sk, "reason": why, "shape": r.get("mode", ""), "prec": ""})
        return r, cursor
    ctx = dict(skillfx.context(camp), situation=c.get("situation") or "", use=c.get("use", True),
               flags=c.get("flags") or [], distance=c.get("distance", 0), game=c.get("game") or "",
               overdraw=c.get("overdraw") is True,   # the player chose to pay a drained power bar in blood
               step=step)   # a combo's reaction step (fusion.run only; never from the AI's own request)
    r = skillfx.adjudicate(camp, sk, c.get("changes") if isinstance(c.get("changes"), list) else [], ctx)
    if "error" in r:
        return r, cursor
    ai = [o for o in r["ops"] if str(o.get("file") or "").lower() != skillfx.FILE.lower()]
    bad = {x[0] for x in p3_guard(ai) + practice.guard(ai, camp)}
    r["ops"] = [o for o in r["ops"] if _key(o) not in bad]
    r["notes"] = list(r["notes"]) + [f"{o.get('op')} {o.get('file', '')}: refused" for o in ai if _key(o) in bad]
    own = [s for s in r["system"] if s.get("op") in P3_OPS and s.get("op") not in ("skill_use", "invoke")]
    if own:
        more, rej, notes = phase3_ops(camp, own, rolls, cursor, outs)
        r["ops"] += more
        r["notes"] += notes + [w for _q, w in rej]
    for s in r["system"]:   # skillfx.md must-fix 5: the game / trade / travel / home / dish / arena modules
        if s in own:
            continue
        g, cursor = _system_op(camp, s, rolls, cursor)
        r["ops"] += g.get("ops") or []
        r["notes"].append(g.get("error") or g.get("note") or skillfx.T["no_owner"].replace("{op}", str(s.get("op"))))
    name = r["note"].split(":", 1)[0]
    SKILL_EVENTS.append({"kind": "use", "skill": sk, "reason": str(c.get("situation") or ""), "shape": r["shape"],
                         "prec": (r.get("precedent") or {}).get("shape", "")})
    for m in r["roll_mods"] if not pre else []:   # a plan act's roll parts already landed on this turn's check
        if m["kind"] == "bonus":
            ROLL_MODS.append({"n": m["n"], "source": f"skill ({name})"})
        else:
            i = next((k for k, o in enumerate(outs or []) if not str(o.get("actor", "")).lower().startswith("npc:")
                      and o.get("degree") in referee.BAD_HERO), None)
            if i is not None:
                g = reroll(outs[i], i, "", f"{name}: re-roll of {outs[i].get('action', '')}")
                r["notes"].append(g.get("note") or g.get("error", ""))
    RIPPLE_SUBJ.extend(r["ripple"])
    return r, cursor


def _depends(camp, c: dict) -> dict:
    """{op depends, kind (rumour / plan / any short word), id, needs [ghost-style needs], place?, label?} -> ripple
    .register; {..., end: true} -> unregister (the rumour died out, the plan ended). -> {note} / {error}."""
    kind, oid = re.sub(r"[^a-z0-9_-]", "", str(c.get("kind") or "").lower())[:24], str(c.get("id") or "").strip()[:80]
    if not kind or not oid or not store.is_save(camp):
        return {"error": "depends: needs kind + id"}
    if c.get("end"):
        return {"note": f"{kind} {oid}: {ripple.unregister(camp, kind, oid)} dependencies dropped"}
    if not isinstance(c.get("needs"), list) or not c["needs"]:
        return {"error": "depends: needs = a list of needs"}
    reg = ripple.register(camp, kind, oid, c["needs"], str(c.get("place") or ""), str(c.get("label") or oid))
    if not reg["stored"]:
        return {"error": "; ".join(f"{i}: {why}" for i, why in reg["errors"]) or "depends: nothing stored"}
    return {"note": "; ".join([f"{kind} {oid} depends on {reg['stored']} subject(s)"]
                              + [f"{i}: {why}" for i, why in reg["errors"]])}


def _system_op(camp, s: dict, rolls, cursor) -> tuple[dict, int | None]:
    """skillfx.md must-fix 5: one skill-use system op -> its owner module's apply_system (data `system_owners`; sizes
    were clamped by adjudicate). A table draw joins the turn's dice like a stir (ledger + STATE rng_cursor).
    -> ({ops, note} | {error} | {} = story only, cursor)."""
    own = skillfx.system_owner(s)
    if not own or not store.is_save(camp):
        return {}, cursor
    try:
        if own == "tavern_games":
            g = tavern_games.apply_system(camp, s, cursor=cursor)
            if g.get("rolls") and "error" not in g:
                if rolls is not None:   # ponytail: assumes the table's cursor = the turn's (it is after /table)
                    rolls.append((g["cursor"] - g["drawn"], g["rolls"][0], g["cursor"]))
                cursor = g["cursor"]
        elif own == "boardgames":
            g = boardgames.apply_system(board_get(camp), s, diceledger.seed_of(camp))
        else:
            g = {"trade": trade, "explore": explore, "housing": housing, "cookfish": cookfish,
                 "arena": arena}[own].apply_system(camp, s)
    except Exception as e:   # noqa: BLE001 - a module refusal is a note, never a lost turn
        g = {"error": f"{own}: {type(e).__name__}: {e}"}
    return ({} if g.get("story") else g), cursor


def phase3_ops(camp, changes: list, rolls: list | None = None, cursor: int | None = None,
               outs: list | None = None) -> tuple[list, list, list[str]]:
    """The AI's Phase 3 requests (docs/features/phase3-wave1-integration.md + phase3-wave2-integration.md) run through
    their code module; the Records ops they return take their place: quest offer / move (done pays) / objective, loot,
    class, title, reaction; wave 2: dungeon (explore.discover), route (add_route), enter / clear (a room), stir
    (a seeded roll from `cursor`, default STATE rng_cursor; each roll -> `rolls` as (cursor before, outcome, cursor
    after) for the dice ledger), animal (housing.add_animal, an optional "limit" first), limit (set_limit). "party"
    stays (Records applies it). Feedback FX events -> FX_EVENTS. -> (changes for Records, rejected [[json, why]], notes
    for the next CODE FACTS). Call inside the turn's transaction. Twin: rust engine::phase3_ops."""
    P3_RECENT.append({str(c.get("op")) for c in changes or [] if isinstance(c, dict) and c.get("op") in P3_OPS + ("party",)})
    rej = p3_guard(changes)
    bad, out, notes = {r[0] for r in rej}, [], []
    for c in changes or []:
        op = c.get("op") if isinstance(c, dict) else None
        if isinstance(c, dict) and _key(c) in bad:
            continue
        if op not in P3_OPS:
            out.append(c)
            continue
        p = {k: v for k, v in c.items() if k not in ("op", "act", "why")}
        if op == "quest" and c.get("act") == "offer":
            v = quests.offer(camp, p)
            r = {"error": "; ".join(v["errors"])} if v["errors"] else \
                {"note": "; ".join([f"{v['quest']['id']} offered"] + v["notes"])}
        elif op == "quest" and "to" in c:
            r = quests.move(camp, str(c.get("id") or ""), str(c["to"]))
            r.setdefault("note", "" if "error" in r else f"{r['id']} {r['from']} -> {r['to']}")
        elif op == "quest":
            r = quests.progress(camp, str(c.get("id") or ""), c.get("objective"))
        elif op == "loot" and c.get("act") == "uncurse":   # double-edged-items.md LOOT-09: the curse is broken
            r = loot.uncurse(camp, str(c.get("name") or ""))
        elif op == "loot":
            r = loot.add(camp, p)
        elif op == "vice":
            r = loot.vice(camp, str(c.get("target") or ""), c.get("tier"))
        elif op == "class":
            r = loot.set_class(camp, p)
        elif op == "title":
            r = loot.add_title(camp, p)
        elif op == "reaction":
            r = trade.shift(camp, str(c.get("faction") or ""), str(c.get("reaction") or ""))
        elif op == "dungeon" and not p.get("floors") and store.is_save(camp):   # sighted: the architect outlines it
            r = explore.ask_outline(camp, p)
        elif op in ("dungeon", "route"):
            v = explore.discover(camp, p) if op == "dungeon" else explore.add_route(camp, p)
            got = v.get("dungeon") or v.get("route")
            if op == "dungeon" and got and isinstance(p.get("needs"), list):   # world-ripple.md must-fix 10
                reg = ripple.register(camp, "dungeon", got["id"], p["needs"], got["place"], got["name"])
                v["notes"] += [f"needs {i}: {why}" for i, why in reg["errors"]]
            r = {"error": "; ".join(v["errors"])} if v["errors"] else {"note": "; ".join(
                [f"{got['id']} found ({len(got['rooms'])} rooms)" if op == "dungeon" else
                 f"road {got['a']} - {got['b']} known"] + v["notes"])}
        elif op == "enter":
            r = explore.enter(camp, str(c.get("room") or ""))
        elif op == "clear":
            r = explore.clear(camp, str(c.get("room") or ""))
            if r.get("dungeon_cleared"):   # world-ripple.md must-fix 10: a cleared dungeon depends on nothing now
                ripple.unregister(camp, "dungeon", (explore.room(camp, r["id"]) or {}).get("dungeon", ""))
        elif op == "stir":
            r = explore.stir(camp, p, cursor=cursor, capability=road_cap(camp))
            if r.get("roll") and rolls is not None:
                rolls.append((r["cursor"] - r["drawn"], r["roll"], r["cursor"]))
                cursor = r["cursor"]
        elif op == "animal":
            lim = housing.set_limit(camp, p["limit"]) if isinstance(p.get("limit"), dict) else {}
            r = housing.add_animal(camp, {k: v for k, v in p.items() if k != "limit"}, buy=False) \
                if p.get("name") or not lim else lim
            if lim.get("note") and r is not lim:
                notes.append(lim["note"])
        elif op == "skill_tags":   # skill-ladder.md: tag a skill once (1 primary + up to 2 secondary)
            r = ladder.tag_skill(camp, str(c.get("skill") or ""), c.get("tags") or [])
            if r.get("notes") and "error" not in r:
                r["note"] = "; ".join([r["note"]] + r["notes"])
        elif op == "skill_evolve":   # a new tag at a rank-up, or a technique {name, tag} (rank = its threshold)
            sk = str(c.get("skill") or "")
            rank = c.get("rank")
            if not isinstance(rank, int) or isinstance(rank, bool):
                sid = practice.normalize_skill(sk, [])[0]
                rank = next((s["rank"] for s in ladder.skills(camp) if s["skill"] == sid), 0)
            r = ladder.evolve(camp, sk, c.get("add"), rank)
        elif op in ("skill_combo", "skill_fuse", "skill_tag"):   # combinatorial-skills.md phase 2 (fusion.py)
            r, cursor = fusion.run(camp, c, lambda u, st, cur: _skill_op(camp, u, u, rolls, cur, outs, st), cursor)
            SKILL_EVENTS.extend(r.pop("events", []))
        elif op == "karma":   # karma.md: weight clamped by this commit's deed tier; the row keeps `why`
            r = karma.add(camp, c)
        elif op in ("mutate", "cure_mutation", "stabilise", "mitigate"):   # body-mutations.md: a crisis = one seeded 2d6
            r = mutations.run(camp, op, c, cursor)
            if r.get("rolls") and rolls is not None:
                rolls.extend(r["rolls"])
                cursor = r["cursor"]
        elif op == "renown":   # reputation-fame.md: stamped here + now, spreads as news (fame.py)
            r = fame.renown(camp, p)
        elif op == "deed":   # reward-proportionality.md: sized now, its REWARDS.md row at commit (rewards.audit)
            r = rewards.deed(camp, p)
        elif op in ("breakthrough", "trial_start", "trial_stage", "foe"):   # ladder-breakthroughs-trials.md: seeded rolls
            if op == "breakthrough" and isinstance(c, dict) and c.get("confirm") is True:
                k = (str(camp), ascend.realm(camp))   # full: the risk preview reaches the player before a confirm counts
                c = c if k in BT_SHOWN else dict(c, confirm=False)
                BT_SHOWN.add(k)
            elif op == "breakthrough":
                BT_SHOWN.add((str(camp), ascend.realm(camp)))
            r = trials.run(camp, op, c, cursor)
            if r.get("rolls") and rolls is not None:
                rolls.extend(r["rolls"])
                cursor = r["cursor"]
        elif op == "forage":   # forage-finds.md: one seeded find roll (dice ledger), FORAGE.md rows
            r = forage.run(camp, c, cursor)
            if r.get("roll") and rolls is not None:
                rolls.append((r["cursor"] - r["drawn"], r["roll"], r["cursor"]))
                cursor = r["cursor"]
        elif op in ("study", "install", "remove", "inscribe"):   # learning-items.md: seeded rolls (study / install)
            r = learning.run(camp, op, c, cursor)
            if r.get("rolls") and rolls is not None:
                rolls.extend(r["rolls"])
                cursor = r["cursor"]
        elif op == "depends":   # world-ripple.md must-fix 10: a stored story thing declares / drops what it rests on
            r = _depends(camp, c)
        elif op in ("skill_effect", "skill_upgrade", "skill_use", "skill_reset", "invoke", "modifier"):   # skillfx.md
            r, cursor = _skill_op(camp, c, p, rolls, cursor, outs)
            if r.get("notes") and "error" not in r:
                r["note"] = "; ".join(x for x in [r.get("note", "")] + r["notes"] if x)
        else:   # limit
            r = housing.set_limit(camp, p)
        if r.get("error"):
            rej.append([_key(c), r["error"]])
            notes.append(pipeline.fill(P3["refused"], {"op": op, "why": r["error"]}))
            continue
        out += r.get("ops") or []
        if r.get("note"):
            notes.append(r["note"])
        _fx(camp, op, c, r)
    return out, rej, notes


def _fx(camp, op: str, c: dict, r: dict) -> None:
    """feedback-fx.md: the FX event of one accepted Phase 3 request (item_get, chest_open, quest_done, title_earned,
    rep_tier on a tier change). + reward-proportionality.md: the request's deed / payment -> rewards.EVENTS."""
    rewards.note(camp, op, c, r)
    afx, anotes = ascend.after(camp, op, c, r)   # ladder-breakthroughs-trials.md: deed / title / fx; a reached map node
    FX_EVENTS.extend(afx)
    P3_NOTES.extend(anotes)
    if op == "loot" and r.get("item"):
        FX_EVENTS.append({"event": "item_get", "name": r["item"]["item"], "rarity": r["item"]["rarity"]})
    elif op == "forage" and r.get("find"):   # forage-finds.md: the find sting (the item card comes with its loot op)
        FX_EVENTS.append({"event": "chest_open", "name": r["find"]["category"], "rarity": r["find"]["rarity"]})
    elif op == "clear" and r.get("ops"):   # chest_open instead of item_get: the rarest thing inside
        name, rar = _best_rarity(camp, [o["name"] for o in r["ops"]])
        FX_EVENTS.append({"event": "chest_open", "name": name, "rarity": rar})
    elif op == "quest" and str(c.get("to")) == "done":
        q = quests.get(camp, str(c.get("id") or ""))
        FX_EVENTS.append({"event": "quest_done", "title": q["title"] if q else str(c.get("id") or "")})
    elif op == "title":
        FX_EVENTS.append({"event": "title_earned", "title": str(c.get("title") or "")})
    elif op == "reaction" and trade.tier(r["from"]) != r["tier"]:
        FX_EVENTS.append({"event": "rep_tier", "faction": r["faction"], "from": r["from"], "to": r["to"],
                          "tier": r["tier"]})


def take_changes(block: str) -> tuple[str, list]:
    """A save block's @@CHANGES list (app / pipeline turns put their Phase 3 requests LAST in the block) -> (the
    block without it, closed by @@END, the requests). No list: (block, [])."""
    m = re.search(r"(?m)^[ \t]*(?:\*\*|> )*@@CHANGES", block)
    if not m:
        return block, []
    return block[:m.start()] + "@@END\n", records.parse_changes(block[m.start():].lstrip(" \t*> "))[0]



def phase3_parts(camp) -> list[str]:
    """phase3_text's parts in order (ops first): a local profile's menu budget picks among them (lowend.pick)."""
    parts = [P3["ops"], P3["loot"], P3["title"]] + ([P3["class"]] if loot.class_of(camp) is None else []) + \
        [pipeline.fill(P3["reaction"], {"reactions": ", ".join(trade.D["reactions"])}), P3["party"],
         pipeline.fill(P3["wave2"], {"max_floors": str(explore.D["max_floors"]), "max_rooms": str(explore.D["max_rooms"]),
                                     "mount_classes": ", ".join(housing.D["mounts"]),
                                     "pet_classes": ", ".join(housing.D["pets"])})]
    # wave 3, only when it applies (the menu is already ~6.8K chars): the ladder rules while a hero skill is untagged
    # or one just ranked up; the arena bout rules while a bout is live
    try:
        if LADDER_ASK[0] or any(not s["tags"] for s in ladder.skills(camp)):
            parts.append(ladder.prompt_text())
        # skillfx.md must-fix 10: invoke + modifier always; compose while a ranked skill has no effect; adjudicate
        # once any has one; upgrade after a rank-up
        fx = {r["skill"] for r in skillfx._skill_rows(camp)}
        bare = any(s["rank"] > 0 and s["skill"] not in fx for s in ladder.skills(camp))
        parts += [skillfx.prompt_text(w) for w, on in (("invoke", True), ("modifier", True), ("compose", bare),
                                                        ("adjudicate", bool(fx)), ("upgrade", bool(fx) and LADDER_ASK[0]))
                  if on]
        parts.append(pipeline.fill(prompts.get("ripple/depends"), {"need_kinds": ripple.D["need_kinds"]}))
        b = arena.ladder(camp).get("bout") if store.is_save(camp) else None
        if b and arena._live(b, clock.now(camp)):
            parts.append(pipeline.fill(prompts.get("games/arena-bout"), {
                "name": arena._foe(arena._db(camp), b["foe"])["name"], "id": b["foe"],
                "cap": str(arena.D["foe_cap"][b["tier"] - 1]), "to_win": str(arena.D["to_win"])}))
    except Exception:   # noqa: BLE001 - optional menu parts: never lose the turn
        pass
    return parts


def _ware_here(camp, ware: str) -> tuple[str, str]:
    """(merchant id, ware name) of the first merchant at the hero's settlement selling `ware` (exact, else a part)."""
    pid = world.find(camp, world.here(needs._st(camp).get("position", "")))
    stock = [(m, w["name"]) for m in trade.merchants_at(camp, pid) for w in trade.stock(camp, m)] if pid else []
    w = ware.strip().lower()
    return next((x for x in stock if x[1].lower() == w), None) or next((x for x in stock if w in x[1].lower()), ("", ""))


def _shop_price(camp, cmd: str, level: int = 1) -> tuple[int | None, str]:
    """/identify /repair /upgrade: the cheapest tier of the first service here that does it, x mult (x the new level
    for /upgrade). -> (price, error: no such service here)."""
    S, st = P3["shops"][cmd], needs._st(camp)
    for svc in S["services"]:
        _i, _t, price, _e = needs._service(camp, st, svc, None, 0.0)
        if price is not None:
            return price * S["mult"] * level, ""
    return None, pipeline.fill(P3["no_shop"], {"services": " / ".join(S["services"]), "what": cmd[1:]})


def code_command(camp, cmd: str, arg: str, text: str = "") -> dict:
    """The code-first commands (code-clock-2a / needs-rest / practice-skills): the app spends the time, ticks the
    needs, logs practice, rolls the night danger and pays coins BEFORE any model call. -> {"note"} (the next turn's
    player text: the AI narrates it, its commit advances 0 minutes) or {"error"} (shown, no turn, nothing changed).
    Ops (coins, eaten item, starvation harm, practice rows) and a night roll go through ONE Records apply as a
    COMMAND turn; the roll joins the dice ledger. /rest = /sleep. Phase 3: /identify /repair /upgrade (loot, paid at a
    service here), /haggle (a seeded round, its roll in the ledger) and /buy (trade); the whole command is ONE
    transaction (a failure rolls back stock / haggle rows too). Twin: rust engine::code_command."""
    with camp.save.tx() if store.is_save(camp) else contextlib.nullcontext():
        return _code_command(camp, cmd, arg, text)


def _code_command(camp, cmd: str, arg: str, text: str) -> dict:
    cmd = "/sleep" if cmd == "/rest" else cmd
    sealed = legacy.writable(camp)   # legacy-ironman.md: a finished run is a read-only memorial
    if sealed:
        return {"error": sealed}
    if cmd in ("/table", "/resign", "/cook", "/bet", "/chess", "/checkers", "/arena", "/race", "/forage"):
        return _game_command(camp, cmd, arg, text)
    t_start = clock.now(camp)
    if cmd == "/eat" and arg:   # fishing-cooking.md: a code-made dish first (hunger by quality + well fed)
        res = cookfish.eat_dish(camp, arg)
        if "error" not in res:
            _apply_cmd(camp, res["ops"], cmd, text or f"{cmd} {arg}")
            return {"note": "[needs] " + res["note"]}
        if not res.get("not_dish"):
            return {"error": res["error"]}
    words = arg.split()
    tiers = {w for ws in needs.D["tier_words"] for w in ws}
    level = difficulty.read(camp)
    ops, rolls, cur0, end, c0 = [], [], 0, 0, None   # rolls: this command's seeded rolls, drawn from cur0 to end
    if cmd in ("/wait", "/timeskip", "/train"):
        skill, dur = "", arg
        if cmd == "/train":
            cal = clock.calendar(camp)
            k = next((i for i in range(1, len(words)) if clock.parse_duration(" ".join(words[i:]), cal) is not None),
                     None)
            if k is None:
                return {"error": USAGE[cmd]}
            skill, dur = " ".join(words[:k]), " ".join(words[k:])
        elif not words:
            return {"error": USAGE[cmd]}
        t0 = clock.now(camp)
        res = clock.pass_time(camp, dur, {"/train": "train_session", "/timeskip": "timeskip"}.get(cmd, "wait"))
        if "error" in res:
            return {"error": res["error"]}
        needs.tick(camp, t0, t0 + res["minutes"])
        fx = needs.effects(camp, level, t0, t0 + res["minutes"])
        ops, note = list(fx["ops"]), res["note"] + (" " + fx["note"] if fx["note"] else "")
        if cmd == "/train":
            c0 = loot.class_of(camp)   # feedback-fx.md level_up: the rank before this session
            pr = practice.log(camp, [{"actor": practice.hero_id(camp), "skill": skill, "minutes": res["minutes"],
                                      "kind": "train"}], prior=ops)
            ops += pr["ops"]
            note = "[practice] " + "; ".join(e["text"] for e in pr["events"]) + "\n" + note
    elif cmd == "/sleep":
        # a companion / the pet keeps watch; at the hero's home here: place "home" + its rest upgrades (housing-mounts.md)
        watch = any(w.lower() == "watch" for w in words) or party.watch(camp) or housing.pet_perk(camp)["watch"]
        home = housing.home_here(camp)
        words = [w for w in words if w.lower() != "watch"]
        tier = words.pop() if words and words[-1].lower() in tiers else None
        res = needs.sleep(camp, " ".join(words) or "a night", place_kind="home" if home else None, watch=watch,
                          tier=tier, level=level, rest_bonus=housing.rest_bonus(camp) if home else 0)
        if "error" in res:
            return {"error": res["error"]}
        ops, note = list(res["ops"]), res["note"]
        if res["roll"]:
            rolls, cur0, end = [res["roll"]], res["cursor"] - res["drawn"], res["cursor"]
    elif cmd in ("/identify", "/repair", "/upgrade"):
        if not arg:
            return {"error": USAGE[cmd]}
        res = getattr(loot, cmd[1:])(camp, arg)
        if "error" in res:
            return {"error": res["error"]}
        price, err = _shop_price(camp, cmd, res.get("level", 1))
        pay, key, err = ([], "", err) if err else needs._pay(needs._st(camp), price)
        if err:
            return {"error": err}
        ops = pay + res["ops"]
        note = res["note"] + (pipeline.fill(P3["paid"], {"price": str(price), "coin": key}) if pay else "")
    elif cmd in ("/haggle", "/buy"):
        words = arg.split()
        qty = int(words.pop()) if cmd == "/buy" and len(words) > 1 and words[-1].isdigit() else 1
        mid, ware = _ware_here(camp, " ".join(words)) if words else ("", "")
        if not words or not mid:
            return {"error": USAGE[cmd] if not words else pipeline.fill(P3["no_ware"], {"ware": " ".join(words)})}
        res = trade.haggle(camp, mid, ware) if cmd == "/haggle" else trade.buy(camp, mid, ware, qty)
        if "error" in res:   # merchant-reactions.md: a short purse gets the merchant's word too (no turn: no fact)
            r = merchant.react(camp, mid, {"kind": "cant_afford", "ware": ware, "qty": qty, "total": res["short"]}) \
                if "short" in res else None
            return {"error": res["error"] + ("\n" + r["text"] if r else "")}
        ops, note = list(res["ops"]), "[trade] " + res["note"]
        r = merchant.react(camp, mid, {"kind": "haggle", "ware": res["ware"], "old": res["old"], "new": res["price"],
                                       "soured": res["soured"]} if cmd == "/haggle" else
                           {"kind": "buy", "ware": res["ware"], "qty": res["qty"], "total": res["total"]})
        if r:   # merchant-reactions.md: the line in the story + the GM's CODE FACTS, so the narration agrees
            note += "\n" + r["note"]
            P3_NOTES.append(r["fact"])
        if cmd == "/haggle":
            ops += practice.log(camp, res["practice"], prior=ops)["ops"]
            rolls, cur0, end = [res["roll"]], res["cursor"] - res["drawn"], res["cursor"]
            m = trade._merchant(trade._db(camp), mid)
            P3_NOTES.append(pipeline.fill(P3["haggle"], {"name": m["name"] if m else mid}))
        else:   # a bought mount is an animal (housing), not a bag item; a refusal rolls the purchase back (raise)
            for o in [o for o in ops if o.get("op") == "item" and o.get("kind") == "mount"]:
                ops.remove(o)
                cls = next((k for k in sorted(housing.D["mounts"], key=len, reverse=True) if k in o["name"].lower()),
                           "horse")
                for _ in range(o["qty"]):
                    a = housing.add_animal(camp, {"name": o["name"], "kind": "mount", "class": cls}, buy=False)
                    if "error" in a:
                        raise ValueError(a["error"])
                    note += "\n[home] " + a["note"]
    elif cmd == "/sell":   # ui-merchant-skilltree-design.md: code prices the buy-back (trade.sell)
        words = arg.split()
        qty = int(words.pop()) if len(words) > 1 and words[-1].isdigit() else 1
        if not words:
            return {"error": USAGE[cmd]}
        res = trade.sell(camp, "", " ".join(words), qty)
        if "error" in res:
            return {"error": res["error"]}
        ops, note = list(res["ops"]), "[trade] " + res["note"]
        r = merchant.react(camp, res["merchant"], {"kind": "sell", "ware": res["item"], "qty": res["qty"], "total": res["total"]})
        if r:   # merchant-reactions.md: the merchant's word on the sale, in the story + CODE FACTS
            note += "\n" + r["note"]
            P3_NOTES.append(r["fact"])
    elif cmd == "/travel":   # dungeons-travel.md: code spends the time + rations and rolls the road; the mount sets the pace
        if not arg:
            return {"error": USAGE[cmd]}
        res = explore.travel(camp, arg, travel_speed(camp), level=level, capability=road_cap(camp))
        if "error" in res:
            return {"error": res["error"]}
        ops, note = list(res["ops"]), res["note"]   # the note carries its own [travel] tag
        rolls, cur0, end = res["rolls"], res["cursor"] - res["drawn"], res["cursor"]
    elif cmd == "/enter":   # a stub room is filled (one AI ask) before the narrated turn: RPGEngine._code_prep
        rid = _room_here(camp, arg)
        if not rid:
            return {"error": USAGE[cmd]}
        res = explore.enter(camp, rid)
        if "error" in res:
            return {"error": res["error"]}
        ops, note = list(res["ops"]), "[explore] " + res["note"]
    elif cmd in ("/stash", "/stable"):   # housing-mounts.md: code-only home moves
        if cmd == "/stash":
            qty = int(words.pop()) if len(words) > 2 and words[-1].isdigit() else 1
            if len(words) < 2 or words[0].lower() not in ("put", "take"):
                return {"error": USAGE[cmd]}
            hid = housing.home_here(camp)
            if not hid:
                return {"error": P3["no_home"]}
            res = (housing.stash_put if words[0].lower() == "put" else housing.stash_take)(camp, hid, " ".join(words[1:]),
                                                                                           qty)
        else:
            a = next((x for x in housing._animals(housing._db(camp)) if x["name"].lower() == arg.strip().lower()
                      or x["id"] == arg.strip()), None) if arg else None
            if not a:
                return {"error": USAGE[cmd]}
            res = (housing.keep if a["active"] else housing.activate)(camp, a["id"])
        if "error" in res:
            return {"error": res["error"]}
        ops, note = list(res.get("ops") or []), "[home] " + res["note"]
    elif cmd == "/use":   # double-edged-items.md LOOT-10: effect + side effect + addiction, by code
        if not arg:
            return {"error": USAGE[cmd]}
        res = loot.use(camp, arg)
        if "error" in res:
            return {"error": res["error"]}
        ops, note = list(res["ops"]), res["note"]
    else:   # /eat [item|meal] [tier]
        tier = words.pop() if words and words[-1].lower() in tiers else None
        res = needs.eat(camp, " ".join(words) or "meal", tier)
        if "error" in res:
            return {"error": res["error"]}
        ops, note = list(res["ops"]), res["note"]
    if cmd in TIME_CMDS or cmd == "/sleep":   # Phase 5: rest / dawn reset skill counters; ripple news arrives on the clock
        ops += _resets(camp, t_start, cmd == "/sleep") + ripple.due_news(camp)
    if cmd in TIME_CMDS:   # quests-bounties.md / housing-mounts.md: deadlines, rent, wages and income run on the clock
        gone = quests.expire(camp)["note"]
        note += "\n" + gone if gone else ""
        hs = housing.settle(camp)
        ops += hs.get("ops") or []
        note += "\n" + hs["note"] if hs.get("note") else ""
    if ops or rolls or clock.now(camp) != t_start:   # phase6-update-audit.md #2: moved time = a commit (.md date)
        _apply_cmd(camp, ops, cmd, text or f"{cmd} {arg}".strip(), rolls, cur0, end)
    fx_rank(camp, c0)
    return {"note": note}


def _resets(camp, t0: int, rest: bool = False) -> list:
    """skillfx.md must-fix 9: hero resources with reset event:rest (a sleep) / event:dawn (the clock crossed into a new
    day since t0) back to start. ponytail: dawn = the day boundary, not sunrise."""
    dm = clock.day_minutes(clock.calendar(camp))
    evs = (["rest"] if rest else []) + (["dawn"] if clock.now(camp) // dm > t0 // dm else [])
    return [o for e in evs for o in skillfx.reset_resources(camp, e)]


def _pending_fx() -> list:
    """skillfx.val's uses-counter ops since the last commit (drained)."""
    out = skillfx.PENDING[:]
    skillfx.PENDING.clear()
    return out


def _shown_md(shown: list[str]) -> str:
    """The lines shown after a scene: a code roll line stays plain (it renders as a dice badge), the rest are italic."""
    return "\n".join(t if t.startswith("[roll ") else f"*{t}*" for t in shown)


def _apply_cmd(camp, ops: list, cmd: str, said: str, rolls=(), cur0: int = 0, end: int = 0) -> None:
    """A code command's ops (and its seeded rolls, drawn from cur0 to end) as ONE Records apply: a COMMAND turn; the
    rolls join the dice ledger (fair-dice-ledger.md) and STATE rng_cursor = end."""
    ops = list(ops) + _pending_fx()
    f = clock.state_fields(camp)
    ctx = {"player_input": said, "mode": "COMMAND", "intent": cmd,
           "world_date_after": f["world_date"], "absolute_day": f["absolute_day"]}
    if rolls:
        ctx.update(rolls=crew.rolls_for_records(list(rolls)), rng_cursor=end)
        CMD_ROLLS.extend(rolls)
    rep = records.apply(camp, ops, ctx)
    if rolls:
        diceledger.append(camp, diceledger.seed_of(camp), rep["turn"], cur0, list(rolls))
    try:   # world-ripple.md must-fix 10: what a code command changed (/buy, /travel, /stash, a game payout...) ripples
        ripple_commit(camp, rep)
    except Exception:   # noqa: BLE001 - the command is committed; a ripple failure never loses it
        pass


LOG_FILES = ("REFEREE.md", "SKILLLOG.md")   # audit logs: never a ripple seed


def ripple_commit(camp, rep: dict, extra: list = ()) -> list:
    """A commit's applied changes (minus the audit logs) + extra seeds -> ripple.on_commit, then the news due now ->
    KNOWLEDGE rows. -> refused requests (log only)."""
    if not store.is_save(camp):
        return []
    seeds = [c for c in rep.get("applied") or [] if not (isinstance(c, dict) and c.get("file") in LOG_FILES)] + list(extra)
    r = ripple.on_commit(camp, seeds, rep["turn"])
    news = ripple.due_news(camp)
    return r["rejected"] + (records.apply(camp, news, {}, turn_file=False)["rejected"] if news else [])


def _seen_view(camp, before: dict | None, paths) -> list[dict]:
    """phase5 gap 6: what a file-writing save (pipeline BOOKKEEP, app-mode @@SAVE blocks) already wrote, as ops the
    Referee can judge: each STATE track that moved since `before` (referee.tracks) -> a stat delta; each story file
    written (THREADS / KNOWLEDGE / ...) -> an append marker (story movement). `_seen` = its index (_seen_split).
    ponytail: tracks + movement only; rows written into other files (items, NPC rows) stay unjudged."""
    if before is None:
        return []
    out, after = [], referee.tracks(camp)
    for k, (v, _mx) in after.items():
        d = v - (before.get(k) or [v])[0]
        if d and k not in needs.NEEDS:   # hunger / fatigue are code-owned (keep restores them)
            out.append({"op": "stat", "key": k, "delta": referee._n(d), "why": "saved block"})
    names = dict.fromkeys(str(p).replace("\\", "/").rsplit("/", 1)[-1] for p in paths or [])
    out += [{"op": "append", "file": n, "text": "(saved block)"} for n in names if n in referee.R["moved_files"]]
    return [dict(o, _seen=i) for i, o in enumerate(out)]


def _seen_split(rf: dict, seen: list) -> tuple[list, list]:
    """The referee's ops -> (the AI's requests to run, corrective ops for what a saved block already wrote: a harm cut
    -> the difference, a refused track move -> its reverse). Seen ops themselves are never applied twice."""
    ai, back = [], []
    for c in rf["ops"][:-1]:
        k = c.get("_seen") if isinstance(c, dict) else None
        if k is None:
            ai.append(c)
        elif c.get("op") == "stat" and 0 <= k < len(seen) and c.get("delta") != seen[k]["delta"]:
            back.append({"op": "stat", "key": c["key"], "delta": referee._n(c["delta"] - seen[k]["delta"]),
                         "why": "referee: harm cap (saved block)"})
    for req, _why in rf["rejected"]:
        try:
            x = json.loads(req)
        except ValueError:
            continue
        if isinstance(x, dict) and "_seen" in x and x.get("op") == "stat":
            back.append({"op": "stat", "key": x["key"], "delta": referee._n(-x["delta"]), "why": "referee: refused (saved block)"})
    return ai, back


def _room_here(camp, text: str) -> str:
    """/enter <room>: a room id, else a room (name: exact, then a part; any case) of the dungeon the hero is in, or of
    the dungeons whose entrance is here. '' = none."""
    t = text.strip().lower()
    if t.startswith("room:"):
        return t
    here = explore._pos(camp)["here"]
    r = explore.room(camp, here) if here.startswith("room:") else None
    ds = [r["dungeon"]] if r else [d["id"] for d in explore._rows(camp, "dungeon", "WHERE place=?",
                                                                   (explore._origin(camp),))]
    rooms = [x for d in ds for x in explore.dungeon(camp, d)["rooms"]] if t else []
    hit = next((x for x in rooms if x["name"].lower() == t), None) or next((x for x in rooms if t in x["name"].lower()), None)
    return hit["id"] if hit else ""


# ---------------------------------------------------------------- wave 3: games (phase3-wave3-integration.md)

def _voice(pid: str, v: dict) -> None:
    """The game's voice prompt (games/*) for the next narrated turn's CODE FACTS (like the haggle voice)."""
    P3_NOTES.append(pipeline.fill(prompts.get(pid), {k: str(x) for k, x in v.items()}))


def _settle_game(camp, cmd: str, res: dict, text: str, minutes: int = 0, kind: str = "craft") -> None:
    """One game step's result -> ONE COMMAND turn: its ops + practice ops, the clock (minutes of `kind`, needs ticked,
    their warned effects), its seeded rolls into the ledger (cursor before = cursor - drawn) and STATE rng_cursor.
    Call inside code_command's transaction (the modules already wrote their own tables)."""
    ops = list(res.get("ops") or [])
    if res.get("practice"):
        ops += practice.log(camp, res["practice"], prior=ops)["ops"]
    if minutes:
        t0 = clock.now(camp)
        used, _c = clock.advance(camp, minutes, kind)
        needs.tick(camp, t0, t0 + used)
        ops += needs.effects(camp, difficulty.read(camp), t0, t0 + used)["ops"]
    rolls = list(res.get("rolls") or ([res["roll"]] if res.get("roll") else []))
    end = res.get("cursor") or 0
    if ops or rolls or minutes:   # phase6-update-audit.md #2: moved time = a commit (.md date)
        _apply_cmd(camp, ops, cmd, text, rolls, end - (res.get("drawn") or 0), end)
    fb = forage.fallback(res.get("find"))   # paid GUI round 1: the GM narrated a fight instead and added no item
    if fb:
        CMD_FINDS.append(fb)


def table_view(camp) -> dict:
    """The tavern table modal's data: {state, legal, view, rules, hints, limits} or {} (no open game)."""
    st = tavern_games.current(camp) if store.is_save(camp) else None
    if not st:
        return {}
    lim = tavern_games.limits(camp)
    return {"state": st, "legal": tavern_games.legal(st, lim.get("have", 0)), "view": tavern_games.view(st),
            "rules": tavern_games.rules(st["game"]), "hints": tavern_games.hints(camp, st), "limits": lim}


def _board_done(camp, g: dict, res: dict, text: str) -> str:
    """After a board move: store the game, or (over) settle it: stake ops + practice on the skill carrying strategy,
    clear BOARD.md. -> the note."""
    st = boardgames.status(g)
    if not st["over"]:
        board_put(camp, g)
        return res.get("note", "")
    s = boardgames.settle(g, needs._coins(needs._st(camp))[0] or "", practice.hero_id(camp))
    for e in s["practice"]:   # skill-ladder.md: practice the skill that supplied the strategy tag
        e["skill"] = ladder.level(camp, boardgames.D["skills"]["roll"])["skill"] or e["skill"]
    _settle_game(camp, "/move", s, text)
    board_put(camp, None)
    _voice("games/board-banter", {"npc": g["npc"] or "the opponent", "notes": res.get("note", "") + "\n" + s["note"]})
    return (res.get("note", "") + "\n" + s["note"]).strip()


def _game_command(camp, cmd: str, arg: str, text: str) -> dict:
    """The code-only game commands (no model call): /table <action>, /resign, /cook, /bet, /chess /checkers <npc>
    [stake], /arena book|yield, /race run. -> {note} ("[games] ...", the next narrated turn) / {error}."""
    words, text = arg.split(), text or f"{cmd} {arg}".strip()
    if cmd == "/table":
        if not words:
            return {"error": USAGE[cmd]}
        res = tavern_games.act(camp, words[0].lower())
        if "error" in res:
            return {"error": res["error"]}
        _settle_game(camp, cmd, res, text)
        st = res["state"]
        if res["done"]:
            _voice("games/casino-banter", {"opponent": st["opponent"] or tavern_games.D["note_vs_house"],
                                           "title": st["title"]})
        return {"note": "[games] " + (res["note"] or res["view"]), "done": res["done"]}
    if cmd == "/forage":   # forage-finds.md: code rolls the find, spends the time; the next turn narrates WHAT
        f = words[0].lower() if words and words[0].lower() in forage.D["focus"] else ""
        res = forage.forage(camp, {"focus": f, "approach": arg[len(f):].strip() if f else arg})
        if "error" in res:
            return {"error": res["error"]}
        if res.get("deed"):   # a completed set: its REWARDS.md row now (owed until the AI pays it)
            rewards.EVENTS.append(res["deed"])
            res["ops"] += rewards.audit(camp, [], difficulty.read(camp))["ops"]
        _settle_game(camp, cmd, res, text, res["minutes"], "wait")
        if res.get("find"):
            FX_EVENTS.append({"event": "chest_open", "name": res["find"]["category"], "rarity": res["find"]["rarity"]})
        return {"note": "[games] " + res["note"], "card": res["note"]}
    if cmd == "/cook":
        recipe, _s, items = arg.partition(":")
        ings = [x.strip() for x in items.split(",") if x.strip()]
        if not recipe.strip() or not ings:
            return {"error": USAGE[cmd]}
        res = cookfish.cook(camp, recipe.strip(), ings, kitchen=housing.craft_bonus(camp))
        if "error" in res:
            return {"error": res["error"]}
        _settle_game(camp, cmd, res, text, res["minutes"], "craft")
        _voice("games/cookfish-voice", {})
        return {"note": "[games] " + res["note"], "card": res["note"]}
    if cmd in ("/chess", "/checkers"):
        if not words:
            return {"error": USAGE[cmd]}
        if board_get(camp):
            return {"error": "A board game is already open: /move, /resign or /boardgame."}
        npc, stake = words[0], int(words[1]) if len(words) > 1 and words[1].isdigit() else 0
        key, have = needs._coins(needs._st(camp))
        if stake and (not key or (have or 0) < stake):
            return {"error": f"Not enough coins for a stake of {stake}."}
        g = boardgames.new_game(cmd[1:], "w" if cmd == "/chess" else "b", stake, npc,
                                boardgames.level_for(ladder.level(camp, boardgames.D["skills"]["roll"], npc)["rank"]))
        if "error" in g:
            return {"error": g["error"]}
        board_put(camp, g)
        return {"note": f"[games] {cmd[1:]} vs {npc} begins (stake {stake}); the hero plays "
                        f"{boardgames.D['sides'][g['hero']]}. /move <move>"}
    if cmd == "/resign":
        g = board_get(camp)
        if not g:
            return {"error": "No board game is open."}
        g = boardgames.resign(g)
        return {"note": "[games] " + _board_done(camp, g, {"note": "The hero resigns."}, text)}
    if cmd == "/bet":
        if len(words) < 2 or not words[-1].isdigit():
            return {"error": USAGE[cmd]}
        r = arena.race_view(camp)
        if not r or r.get("state") != "open":
            return {"error": "No open race: /race enter|watch first."}
        res = arena.bet(camp, r["id"], " ".join(words[:-1]), int(words[-1]))
    elif cmd == "/arena" and words and words[0].lower() in ("book", "yield"):
        if words[0].lower() == "yield":
            res = arena.forfeit(camp)
        else:
            want = " ".join(words[1:]).lower()
            foe = next((f for f in arena.ladder(camp).get("foes", []) if want in (f["id"].lower(), f["name"].lower())),
                       None) if want else None
            if not foe:
                return {"error": USAGE[cmd]}
            res = arena.book(camp, foe["id"])
    elif cmd == "/race" and words and words[0].lower() == "run":
        r = arena.race_view(camp)
        if not r or r.get("state") != "open":
            return {"error": "No open race."}
        res = arena.run(camp, r["id"])
        if "error" not in res:
            res["ops"] = list(res["ops"]) + _hook_ops(camp, res.get("hooks"))
            _voice("games/arena-commentary", {})
    else:
        return {"error": USAGE.get(cmd, "Usage: see /help")}
    if "error" in res:
        return {"error": res["error"]}
    _settle_game(camp, cmd, res, text)
    return {"note": "[games] " + res["note"], "card": res["note"] if cmd == "/race" else ""}


def _ghost_keep(text: str, key: str, store_fn, done: tuple) -> list[str]:
    """A ghost pass reply (one JSON object with `key`) -> store_fn -> the errors for the one retry, only when nothing
    was done (a retry would redo the done ones)."""
    ai = next((v for v in crew._objects(text) if isinstance(v, dict) and key in v), None)
    if ai is None:
        return [f'no JSON object with "{key}"']
    r = store_fn(ai)
    if any(r.get(k) for k in done):
        return []
    return [f"{a}: {b}" for a, b in r.get("errors") or []] or [r.get("error") or "nothing changed"]


def _hook_ops(camp, hooks) -> list:
    """arena-races.md hooks ({op title} / {op reaction}) -> their module's Records ops (phase3_ops does the routing;
    a title rank-up also fires the feedback FX level_up)."""
    if not hooks:
        return []
    ops, _rej, notes = phase3_ops(camp, list(hooks))
    P3_NOTES.extend(notes)
    for h in hooks:
        if h.get("op") == "title":
            FX_EVENTS.append({"event": "level_up", "archetype": "Arena", "rank": h.get("title", "")})
    return ops
from ..memory.compaction import compact_native, log_prompt_size, scene_key

WRITING = "● the GM is writing…"
PREPARING = "● the GM is preparing the scene…"
SCENE_MIN = 300   # chars: pre-tool text shorter than this is a note, not the scene
SAVING = "● the GM is saving the turn…"
DIAL_ROLES = ("plan", "narrate", "scene", "prep", "world_prep")   # roles whose rules end with difficulty.prompt_lines
MAX_ROUNDS = 60   # last-resort cap on model calls per _turn; the real loop stop is Sandbox.looping() (STRIKES)
STUCK = "*(The GM lost the thread for a moment. Say what you do next.)*"
# A played turn that wrote no file: the model narrated (often claiming "turn locked") but never committed, so the
# save falls behind the story. The engine asks once, silently (twin: rust engine::COMMIT_NUDGE).
COMMIT_NUDGE = prompts.get("engine/commit-nudge")

WRAPPER = prompts.get("engine/wrapper") + pipeline.P["formatting"] + leakguard.CONFIDENTIAL.replace("{", "{{").replace("}", "}}")


SAVE_MARK = "@@SAVE"
# a line starting with any of these (after whitespace / a "**" or "> " lead-in) starts the hidden save block
MARKS = (SAVE_MARK, "@@FILE", "@@APPEND", "@@SECTION", "@@ROW", "@@END", "@@CHANGES")   # @@CHANGES: crew (records.py)
_FENCE = re.compile(r"```[A-Za-z0-9_-]*")


def _fence(head: str, partial: bool = False) -> bool:
    """A code-fence line (``` or ```text), or with partial=True an unfinished line that could still become one."""
    s = head.strip(" \t\r\n")
    return bool(_FENCE.fullmatch(s)) or (partial and s in ("`", "``"))


def _bare(line: str) -> str:
    """A line with its lead-in dropped: whitespace, then any "**" / "> " (a marker the model put in bold or a quote)."""
    s = line.lstrip(" \t")
    while s.startswith(("**", "> ")):
        s = s[2:].lstrip(" \t")
    return s


def _is_mark(line: str) -> bool:
    return _bare(line).startswith(MARKS)


CHANGES_IN = "@@CHANGES"


def _tail_mark(line: str) -> int:
    """How many chars of a partial line's end are the start of "@@CHANGES" (held back until the next chunk says what they are)."""
    return next((n for n in range(len(CHANGES_IN) - 1, 0, -1) if line.endswith(CHANGES_IN[:n])), 0)


def _could_mark(part: str) -> bool:
    """An unfinished line (no newline yet) that could still become a marker line."""
    s = _bare(part)
    return s in ("*", ">") or any(m.startswith(s) for m in MARKS)


LEAD_MAX = 160   # a message's first paragraph up to this long, followed by a --- rule, is a planning note


def _head_id(line: str) -> str | None:
    """paid run 12-16: '## T0004 – A Slow Morning' -> '## A Slow Morning'; a heading that is only a turn id -> '' (the
    line goes); any other line -> None (unchanged). The turn id is the save's bookkeeping, never the story's."""
    s = line.lstrip(" \t")
    h = len(s) - len(s.lstrip("#"))
    rest = s[h:].lstrip(" \t")
    if not h or rest[:1] not in ("T", "t") or len(rest) < 2:
        return None
    k = 1
    while k < len(rest) and rest[k].isascii() and rest[k].isdigit():
        k += 1
    if k < 4 or rest[k:k + 1].isalnum():
        return None
    tail = rest[k:].lstrip(" \t-–—:·.|")
    return s[:h] + " " + tail if tail.strip() else ""


def _lead_note(buf: str, final: bool = False) -> str | None:
    """paid run 12-16 ("Good, Qin Shou is ready. Now for the world.\\n\\n---\\n\\n<the opening>"): a message's first
    paragraph, when short (LEAD_MAX) and followed by a ---/***/___ rule, is a planning note: it and the rule go.
    -> the text to show from (buf itself when there is no note), None = undecided (wait for more; final: the message
    ended, so decide now)."""
    lines = buf.split("\n")
    full, part = lines[:-1], lines[-1]
    i = 0
    while i < len(full) and not full[i].strip():
        i += 1
    j = i
    while j < len(full) and full[j].strip():
        j += 1
    para = "\n".join(full[i:j])
    if len(para) > LEAD_MAX or "@@" in para or para.lstrip().startswith("#") or j - i > 1:   # a note is ONE line
        return buf
    if j == len(full):   # the paragraph is still open
        return buf if final or "@@" in part or len(para) + len(part) > LEAD_MAX else None
    k = j
    while k < len(full) and not full[k].strip():
        k += 1
    if k == len(full):   # the next line is not complete yet (a rule is short)
        return buf if final or "@@" in part or len(part.strip()) > 8 else None
    d = full[k].strip()
    if len(d) >= 3 and len(set(d)) == 1 and d[0] in "-*_":
        rest = "\n".join(lines[k + 1:]).lstrip("\r\n")
        return rest if rest or final else None   # the blank lines after the rule go too
    return buf


class SaveFilter:
    """App-driven turns, stage 2: everything from a line starting with a block marker (@@SAVE, or a stray @@FILE /
    @@APPEND / @@SECTION / @@END) on is hidden from the player and kept for parse_block. A partial line that could
    still become a marker is held back, so no piece of it reaches the screen (or the corner loader) even when it is
    split across stream chunks. A code-fence line (``` / ```text) right before the block is hidden too (the one after
    @@END is inside the captured block). The story's own text is tidied too: a planning note before a --- rule at a
    message's start goes (_lead_note), a heading loses its turn id (_head_id). Twin: rust engine::SaveFilter."""

    def __init__(self):
        self.hold, self.bol, self.cap = "", True, None
        self.lead, self.lead_done = "", False   # a message's first paragraph, held until _lead_note decides
        self.blocks: list[str] = []
        self.cuts: list[bool] = []   # per block: its message was cut off by the token limit (parse it as unclosed)

    def feed(self, text: str) -> str:
        """Streamed text in -> the part safe to show."""
        if self.cap is not None:
            self.cap += text
            return ""
        if not self.lead_done:
            got = _lead_note(self.lead + text)
            if got is None:
                self.lead += text
                return ""
            self.lead, self.lead_done, text = "", True, got
        buf, self.hold, out, i = self.hold + text, "", [], 0
        while i < len(buf):
            j = buf.find("\n", i)
            end = len(buf) if j < 0 else j + 1
            line = buf[i:end]
            k = line.find(CHANGES_IN)
            if k >= 0 and not (self.bol and _is_mark(line)):
                # full-1: a change list anywhere in a line (after `, #, -, prose) is still the block, never story
                out.append(line[:k].rstrip(" 	*#>`_-"))
                self.cap = buf[i + k:]
                break
            if j < 0 and _tail_mark(line) and not (self.bol and _could_mark(line)):
                p = len(line) - _tail_mark(line)
                out.append(line[:p])
                self.hold, self.bol = line[p:], self.bol and p == 0
                break
            if self.bol:
                if _is_mark(line):
                    self.cap = buf[i:]
                    break
                if j < 0 and (_could_mark(line) or _fence(line, True) or line.lstrip(" \t").startswith("#")):
                    self.hold = line   # a heading waits for its whole line (_head_id)
                    break
                h = _head_id(line)
                if h is not None:
                    out.append(h)
                    i = end
                    continue
                if j >= 0 and _fence(line):
                    # a ``` / ```text line right before the block is part of it: wait for the next line
                    k = buf.find("\n", end)
                    nxt = buf[end:len(buf) if k < 0 else k + 1]
                    if _is_mark(nxt):
                        self.cap = buf[end:]
                        break
                    if k < 0 and _could_mark(nxt):
                        self.hold = buf[i:]
                        break
            out.append(line)
            i, self.bol = end, j >= 0
        return "".join(out)

    def finish(self, cut: bool = False) -> str:
        """A message (or the turn) ended: a captured block is kept (cut = the provider stopped it at the token limit);
        a held partial marker is dropped, never shown. Returns held text that turned out to be prose (a fence line
        not followed by a block, a trailing ``` with no newline) — the caller shows it."""
        pre = ""
        if not self.lead_done:   # the message ended before _lead_note decided: decide now
            self.lead_done, lead = True, _lead_note(self.lead, True)
            self.lead = ""
            pre = self.feed(lead)
        self.lead_done = False   # the next message starts with its own first paragraph
        if self.cap is not None:
            self.blocks.append(self.cap)
            self.cuts.append(cut)
        h, out = self.hold, ""
        if "\n" in h:
            out, h = h[:h.index("\n") + 1], h[h.index("\n") + 1:]
        if h and not _could_mark(h):
            t = _head_id(h) if self.bol or out else None
            out += h if t is None else t
        self.hold, self.bol, self.cap = "", True, None
        return pre + out


def parse_block(text: str, cut: bool = False) -> tuple[list[dict], list[dict]]:
    """@@SAVE / @@FILE path / @@APPEND path / @@SECTION path ## heading / @@ROW path (table rows) / @@END (markers at line start, a "**" or "> "
    lead-in allowed) -> (Sandbox.save files, dropped). Content is the exact text between a marker line and the next
    one; other @@ lines are content. An unclosed block (no @@END, or `cut`: the reply hit the token limit) drops its
    last entry when it is an @@FILE / @@SECTION / @@ROW (it may be cut short: a partial file would overwrite a whole one); a
    trailing @@APPEND keeps what it has."""
    files: list[dict] = []
    cur, closed = None, False
    for line in re.findall(r"[^\n]*\n|[^\n]+", text):   # lines end at \n only (rust split_inclusive)
        b = _bare(line)
        if b.startswith("@@"):
            t = b.strip()
            if line.lstrip(" \t").startswith("**") and t.endswith("**"):
                t = t[:-2].rstrip()
            word, *rest = t.split(None, 1)
            rest = rest[0] if rest else ""
            if word in ("@@FILE", "@@APPEND", "@@SECTION", "@@ROW"):
                path, head = (rest.split(None, 1) + [""])[:2] if word in ("@@SECTION", "@@ROW") else (rest.strip(), "")
                cur = None
                if path and (word != "@@SECTION" or head.strip().startswith("## ")):
                    cur = {"path": path, "content": "", "append": word == "@@APPEND"}
                    if word == "@@SECTION":
                        cur["section"] = head.strip()
                    if word == "@@ROW":
                        cur["rows"] = head.strip() or True   # "@@ROW path field" + a bare value also works
                    files.append(cur)
                continue
            if word == "@@END":
                closed = True
                break
            if word == SAVE_MARK:
                continue
        if cur is not None:
            cur["content"] += line
    if (cut or not closed) and cur is not None and not cur["append"]:
        files.pop()
        return files, [cur]
    return files, []


EMPTY = "(empty reply)"   # stands in for an empty model reply in a repair / nudge conversation (never sent empty)
RNG_MAX = 1_000_000       # a STATE rng_cursor above this is a corrupt row: the dice stream restarts at 0 (+ notice)
TRUNCATED = {"max_tokens", "length"}   # stop reasons that mean the reply hit the token limit (all providers)


def patch_cursor(state: str, cursor: int) -> str:
    """STATE.md with its rng_cursor row set to `cursor` (the app owns the dice stream): tools.patch_row. Twin: rust
    engine::patch_cursor."""
    return patch_row(state, "rng_cursor", str(cursor))


def cut_pointers(text: str) -> str:
    """App mode has no topic tool: every ` [topic `id`]` pointer (and the space before it) is cut from the prompt.
    Twin: rust engine::cut_pointers."""
    return re.sub(r" ?\[topic `[^`\n]*`\]", "", text)


def converse_caches(model: str) -> bool:
    """Bedrock Converse takes a cachePoint for Claude and Nova models only (AWS prompt-caching docs, 2026-11): not
    Qwen / Llama / Mistral, whose calls pay every input token (token-cuts.md)."""
    m = (model or "").lower()
    return "anthropic." in m or "amazon.nova" in m


def schema_rejected(status, body: str) -> bool:
    """Structured output is turned off only when the server says it is the problem: a 400/422 naming the format
    (any other error — auth, network, rate limit — is raised as it is). Twin: rust engine::schema_rejected."""
    b = body.lower()
    return status in (400, 422) and any(k in b for k in ("response_format", "format", "json_schema"))


def _plan_mem(camp, mem: str) -> str:
    """The Director's memory + the skillfx plan rules (skill_acts / rulings) while the hero has a skill or a modifier
    waits for a ruling (phase5 gaps 1 + 4)."""
    try:
        on = bool(ladder.skills(camp)) or bool(skillfx.ruling_lines(camp))
        return "\n\n".join(x for x in (mem, skillfx.prompt_text("plan") if on else "") if x)
    except Exception:   # noqa: BLE001 - an optional prompt part: never lose the turn
        return mem


def _say(prep: dict):
    """referee.md must-fix 3: the in-story correction the referee left for this turn, shown first (code text)."""
    s = (prep.get("referee") or {}).get("say", "")
    if s:
        yield ("delta", f"*{s}*\n\n")


def _transient(e: Exception) -> bool:
    """phase6-robustness.md, the retry rule of both apps (rust engine::retried): a connection error or 408 / 409 /
    429 / 5xx is worth sending again; a timeout never is (600 s of silence twice more = a 30-minute hang); 4xx not."""
    name = type(e).__name__
    if "Timeout" in name or isinstance(e, TimeoutError) or "timed out" in str(e).lower():
        return False
    code = getattr(e, "status_code", None)
    r = getattr(e, "response", None)
    if code is None and isinstance(r, dict):   # botocore ClientError
        code = (r.get("ResponseMetadata") or {}).get("HTTPStatusCode")
    if isinstance(code, int):
        return code in (408, 409, 429) or 500 <= code < 600
    return isinstance(e, ConnectionError) or name in ("APIConnectionError", "EndpointConnectionError",
                                                      "ConnectionClosedError")


def _retry_wait(e: Exception, i: int) -> float:
    h = getattr(getattr(e, "response", None), "headers", None)
    try:
        return min(8.0, max(0.0, float(h.get("retry-after")))) if h and h.get("retry-after") else 0.5 * 2 ** i
    except (TypeError, ValueError):
        return 0.5 * 2 ** i


def _kill(x) -> None:
    """Close a provider stream from another thread (esc): a blocked read returns at once."""
    try:
        sock = x.fp.raw._sock   # urllib (native Ollama): shut the socket, a recv blocked on it wakes up
        sock.shutdown(2)
    except Exception:   # noqa: BLE001 - not a urllib response / already closed
        pass
    for close in (getattr(x, "close", None), getattr(x.get("stream"), "close", None) if isinstance(x, dict) else None):
        try:
            if close:
                close()
        except Exception:   # noqa: BLE001 - a stream that is already gone
            pass


class _Live:
    """The turn's open provider streams (phase6-robustness.md): esc closes them, so a silent provider never keeps
    the worker (and the next turn, behind the turn lock) waiting. Twin: rust has no portable abort for a blocking
    read; there HTTP_TOTAL / HTTP_IDLE bound it."""

    def __init__(self):
        self.items, self.cancelled, self.lock = [], False, threading.Lock()

    def add(self, x) -> None:
        with self.lock:
            self.items.append(x)
            dead = self.cancelled
        if dead:
            _kill(x)
            raise Cancelled("turn cancelled")

    def close_all(self) -> None:
        with self.lock:
            self.cancelled, items = True, list(self.items)
        for x in items:
            _kill(x)


class Cancelled(BaseException):
    """The player cancelled the turn (Esc): nothing is saved. A BaseException: the turn's error nets (which report and
    record a failed call) let it through to send."""


def _drain(gen):
    """Run a generator for its return value, dropping what it yields (the hidden PLAN / BOOKKEEP calls)."""
    try:
        while True:
            next(gen)
    except StopIteration as e:
        return e.value


class RPGEngine:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.client = make_client(cfg)
        pack = skillpack.load()
        # custom / local endpoints get the reduced rules (silent; see config.is_custom_endpoint)
        self.reduced = is_custom_endpoint(cfg)
        self.sandbox = Sandbox(pack, Path(cfg.games_dir), reduced=self.reduced)
        # the leak filter always knows the FULL rules, whatever this session is served
        self._known = leakguard.known(pack.get("sections", {}))
        self.system = WRAPPER.format(
            core=self.sandbox.stage_text("begin") or "(embedded rules missing — run make_skillpack.py)",
            fx_list=", ".join(fx.available_effects()) or "(none bundled)",
        )
        # app-driven turns (docs/features/app-driven-turns.md): rules + save files pre-loaded, fewer tools
        self.app = app_mode(cfg)
        # stage 4: play turns run PLAN -> dice -> NARRATE -> BOOKKEEP; setup turns and bad plans run as app mode
        self.pipe = turn_mode(cfg) == "pipeline"
        # agent-crew.md: play turns run Director + cast agents (parallel) -> app dice -> Scene Writer -> Records
        self.crew = turn_mode(cfg) == "crew"
        self._idle_thread = None   # the crew's idle wave of the last turn (tests join it)
        self._s5_full = "\n\n".join(pack["sections"][i]["text"] for i in pack.get("stages", {}).get("s5", [])
                                     if i in pack.get("sections", {}))
        self._schema_ok = True   # the server takes structured output (cleared when it rejects response_format)
        self._usage_ok = True    # the OpenAI-compatible server takes stream_options include_usage
        self._tool_ok = True     # Bedrock Converse takes a forced tool for structured replies (cleared on refusal)
        # low-end-phase-AB.md: a local profile = shared prompt prefix, budgets, single call, Ollama options
        self._lp = lowend.profile(cfg)
        self._b = self._lp["b"] if self._lp else None
        self._single = bool(self._lp and self._lp["single_call"])
        self._pre = ""           # the shared prefix of the campaign being played (profile only)
        self._want: set[str] = set()   # this turn's relevance words (move + present cast + place)
        self._move = ""          # the player's move text of the turn being played (price lines)
        self._dramatic = False   # the last plan marked its beat dramatic: this turn's NPC agents may speak long
        stages = pack.get("stages", {})
        self._s5_secs = [pack["sections"][i]["text"] for i in stages.get("s5", []) if i in pack.get("sections", {})]
        self._last_scene = ""    # the scene the player saw last (PLAN / NARRATE continue from it)
        self._cut = False        # the last model call stopped at the token limit (its save block may be cut short)
        self._scope: Path | None = None   # play turns: block saves stay inside this campaign
        self._failed = False     # this turn hit a provider error (no commit nudge after it)
        self.loaded: Path | None = None   # the campaign the app opened (Load Game); set by app.py before the first send
        self._phase = "setup"
        self._level, self._dial = difficulty.DEFAULT, ""   # consequence dial of the played campaign (_apply_dial)
        self.pass_out = ""   # needs.effects pass-out note of the last commit: app.py runs a forced sleep next
        self._due, self._p2, self._keep = [], None, None   # Phase 2 per turn (send resets; _app_prep fills)
        self._wear: list[str] = []   # Phase 3: skill terms of this turn's hero checks (loot.wear at the commit)
        self._outs: list[dict] = []   # wave 3: this turn's rolled outcomes (arena.score at the commit)
        self._scene0 = ""
        self._at0 = ""   # the world place the hero stood in when the play turn began (the travel-time floor)
        self._road0 = ""   # ... and the road it had stopped on (STATE position road=; that road counts half done)
        self._intents, self._present, self._fired = [], [], []   # Phase 5: cast intents / ids (referee), ghost fires (ripple)
        self._prep: dict = {}   # app mode: this turn's prep rows (the referee's say)
        # phase5 gaps: plan skill acts resolved with the dice (-> commit requests), the dice ledger list (rolls +
        # pre-scene re-rolls), STATE tracks before a file-writing save (the referee's view of BOOKKEEP / app blocks)
        self._pre_reqs: list[dict] = []
        self._ledger: list[dict] = []
        self._pre_tracks: dict | None = None
        self._saved_paths: list[str] = []
        self.ironman: bool | None = None   # New Game's Ironman choice: legacy.start at the first commit (app.py sets it)
        self.ended: dict = {}   # legacy.on_turn of the last commit ({ended, cause}): app.py shows the death screen
        self._classic = self.system
        self._tools = [t for t in TOOL_SCHEMAS if t["name"] in memory.APP["tools"]] if self.app else TOOL_SCHEMAS
        if self.app:
            self.system = self._app_system("setup")
        self.messages: list[dict] = []
        # index in self.messages of each player turn's user message; old turns are compacted after every send
        # (compaction.py: tool traffic stubbed, old prose capped, nothing removed — durable state is in the saves)
        self._turn_starts: list[int] = []
        self._turn_scenes: list[str] = []   # v2-A: each turn's scene key (compaction.scene_key), recorded after it

        # OpenAI-compatible providers want tools in {type:function, function:{...}} form.
        self._oai_tools = [
            {"type": "function", "function": {
                "name": t["name"], "description": t["description"],
                "parameters": t["input_schema"]}}
            for t in self._tools
        ]
        # Bedrock Converse (non-Claude, e.g. Qwen) wants tools as toolSpec entries.
        self._bedrock_tools = [
            {"toolSpec": {"name": t["name"], "description": t["description"],
                          "inputSchema": {"json": t["input_schema"]}}}
            for t in self._tools
        ]
        # Claude (BYOK or Bedrock) streams via the Anthropic SDK; non-Claude Bedrock
        # (Qwen, …) uses the boto3 Converse API; OpenAI-compatible uses chat.completions.
        self._use_converse = self.cfg.provider == "bedrock" and not is_bedrock_claude(self.cfg)
        self._noticed: set[str] = set()   # Ollama context notices already shown this session ("full" / "cut")
        self._calls = 0                   # Ollama tool calls carry no id: call_<n>, unique per session
        self._cw = cguard.Watch()         # content-guard.md: this turn's output watch (send sets it)
        self._retrying, self._hint = False, ""   # content-guard.md: the one rewrite of a turn whose reply the guard refused
        self.cancel = threading.Event()   # phase6-robustness.md: Esc while a turn runs (the app sets it)
        self._turn_lock = threading.Lock()
        self._live = _Live()
        self._fire: dict = {"timed": [], "event": [], "prep": None}
        self._rate = cguard.rating_line("")   # the rating line every model call carries (send sets it per campaign)

    def send(self, user_text: str) -> Iterator[tuple[str, str]]:
        """phase6-robustness.md: any error the turn did not handle itself (a full disk in the prep, a bug) becomes one
        error line, never a dead worker (the app's prompt would stay disabled). Whatever it wrote before is whole
        transactions only; the turn's commit is one. Twin: rust send returns Err."""
        with self._turn_lock:   # a cancelled turn still unwinding finishes before the next one starts
            self.cancel.clear()
            self._live = _Live()
            self._fire = {"timed": [], "event": [], "prep": None}
            n0, t0 = len(self.messages), len(self._turn_starts)
            self._cw, self._retrying, self._hint = cguard.Watch(), False, ""
            try:
                yield from self._send(user_text)
                # content-guard.md: the reply was refused (output only; a refused move made no Watch): discard the turn and
                # run the SAME move once more with a hidden rewrite hint. Every turn mode funnels through here.
                if self._cw.refused and self._cw.retry and not self._failed and not self.cancel.is_set():
                    self._unsaved()
                    del self.messages[n0:], self._turn_starts[t0:], self._turn_scenes[t0:]
                    self._retrying, self._hint = True, cguard.T["retry_hint"]
                    yield from self._send(user_text)
            except Cancelled:
                pass
            except Exception as e:   # noqa: BLE001 - the last net under a turn
                if not self.cancel.is_set():
                    if self.messages and self.messages[-1].get("role") == "user":
                        self._record_close()
                    yield ("error", f"{type(e).__name__}: {e}")
            finally:
                self._retrying, self._hint = False, ""
                self._unsaved()
            if self.cancel.is_set():   # Esc: nothing saved, the turn leaves no trace in the history
                del self.messages[n0:], self._turn_starts[t0:], self._turn_scenes[t0:]

    def abort(self) -> None:
        """esc (app.py): cancel the running turn and close its open provider streams (a silent server returns now)."""
        self.cancel.set()
        self._live.close_all()

    def _opened(self, fn, side=None):
        """Open a provider stream (the HTTP request): the shared retry rule (_transient: connection / 408 / 409 / 429 /
        5xx up to twice, never a timeout; the SDKs' own retries are off, make_client); a turn's stream (side None) is
        registered so esc can close it."""
        for i in range(3):
            try:
                x = fn()
                break
            except Exception as e:
                if i == 2 or not _transient(e):
                    raise
                time.sleep(_retry_wait(e, i))
        if side is None:
            self._live.add(x)
        return x

    @contextlib.contextmanager
    def _streaming(self, open_fn, side=None):
        """`with client.messages.stream(...)` with _opened (the request is made on enter); closed at the end."""
        s = self._opened(lambda: open_fn().__enter__(), side)
        try:
            yield s
        finally:
            getattr(s, "close", lambda: None)()

    def _check(self) -> None:
        """phase6-robustness.md: the player pressed Esc: stop at the next streamed piece / before any commit."""
        if self.cancel.is_set():
            raise Cancelled("turn cancelled")

    def _unsaved(self) -> None:
        """The turn ended without its commit (cancel, provider error, a failed commit): undo its journalled doc writes."""
        camp = self.sandbox.campaign or self.loaded
        if store.is_save(camp):
            try:
                if camp.save.restore():
                    store.refresh(camp.save)   # the typed view the HUD reads follows the docs back
            except Exception as e:   # noqa: BLE001 - load restores it then (open_campaign)
                self._m.event("restore_error", f"{type(e).__name__}: {e}")

    def _record_close(self) -> None:
        """Close a turn whose user message is already in the history (user / assistant alternation)."""
        self.messages.append({"role": "assistant", "content": [{"text": STUCK}] if self._use_converse else STUCK})

    def _send(self, user_text: str) -> Iterator[tuple[str, str]]:
        """One player turn. Every provider path funnels through here, so the leak guard
        sits once on the shown text (deltas) — tool traffic is never shown to the player.

        Events: ("mark","") a new assistant message starts · ("delta",text) streamed prose ·
        ("discard","") drop the text since the last mark (it was only a short pre-tool note,
        not the scene) · ("status",text) friendly status line · ("error",text)."""
        leakguard.check_request(user_text)
        camp0 = self.sandbox.campaign or self.loaded   # content-guard.md: player input is checked before any generation
        act, said = cguard.screen_input(user_text, camp0, self.cfg)
        if act in ("refuse", "support"):   # support: a crisis notice (content-guard.md), no model call, no turn
            yield ("mark", "")
            yield ("delta", said)
            return
        user_text = said
        self._cw = cguard.Watch(camp0, self.cfg, user_text)
        self._cw.retry = not self._retrying   # the first attempt: a refusal is rewritten once, not shown
        self._rate = cguard.rating_line(cguard.rating(camp0))
        self._turn_starts.append(len(self.messages))
        guard = leakguard.Stream(self._known)
        writes = self.sandbox.writes
        self.sandbox.begin_turn()
        self._m = m = metrics.Turn()   # v2-C: per-turn metrics line (never the UI)
        self._failed = False
        self._due, self._p2, self._wear, self._outs = [], None, [], []   # Phase 2: events fired this turn; the single GM's time report (play turns)
        self._at0 = self._road0 = ""
        self._intents, self._present, self._cp, self._prep = [], [], None, None   # _cp / _prep: once per turn
        self._pre_reqs, self._ledger, self._pre_tracks, self._saved_paths = [], [], None, []
        skillfx.RULINGS.clear()
        # problem 2: a play turn of a known campaign gets the save's MEMORY block (the setup turn
        # has no campaign yet; the commit-nudge round below gets none)
        camp = self.sandbox.campaign
        play = False
        self._apply_dial(camp or self.loaded if self.app else camp)   # before _set_phase: the play prompt carries it
        if self.app:   # the opened (loaded) campaign counts too; its play turns carry the FILES section
            camp = camp or self.loaded
            play = camp is not None and (camp / "STATE.md").is_file()
            self._set_phase("play" if play else "setup")
        rated = cguard.rated(self.system, self._rate)   # content-guard.md: the rating line on the single-GM prompt
        if rated != self.system:
            self.system = rated
            if self.messages and self.messages[0].get("role") == "system":
                self.messages[0] = {"role": "system", "content": self.system}
        self._scope = camp if play else None   # a block never writes outside the campaign being played
        if play and store.is_save(camp):
            camp.save.stage()   # phase6-robustness.md: this turn's doc writes count only once its commit lands
        if play:   # test 1c: play never runs on an unlocked all-zero hero (setup skipped P4/P5): code finishes the sheet
            fixed = records.hero_fallback(camp)
            if fixed:
                m.event("hero_fallback", fixed)
                yield ("status", f"The hero sheet was unfinished: {fixed}.")
        metrics.role("gm")
        if play:   # the relevance words: every tier (the request menu, token-cuts.md cut 4)
            self._pre = self._prefix(camp) if self._lp else ""
            try:
                h = hud.read(camp)
                self._want = lowend.words(user_text, " ".join(h["present"]), h["position"])
            except Exception:   # noqa: BLE001 - relevance is an extra
                self._want = lowend.words(user_text)
            self._move = user_text
            self._at0 = explore._origin(camp) if store.is_save(camp) else ""   # before any save of this turn moves the hero
            self._road0 = explore._pos(camp).get("road", "") if store.is_save(camp) else ""
            self._scene0 = self._last_scene   # the scene the player answers (needs.claim_guard)
        if (self.pipe or self.crew) and play:
            flt = SaveFilter()
            if (yield from (self._crew if self.crew or self._single else self._pipeline)(user_text, camp, flt, guard)):
                yield from (("status", n) for n in ollamactl.take_notices())   # low-end-phase-CDE.md §D
                return self._end_turn(False, writes)
            m.fallback = True   # the plan stayed bad: this turn runs in app mode (nothing was shown yet)
        pack = None   # group1: the pack start's game.db root (the brief named the hero)
        if play:
            prompt = memory.for_turn(camp, user_text, switch_on(self.cfg.memory), True, self._b)
            self.sandbox.attached = set(memory.attached(prompt))
            prompt = self._app_prep(camp, prompt)
            yield from _say(self._prep)   # referee.md: the in-story correction first (before the GM's reply)
        elif self.app:   # test 1b: a pack start carries the unpacked folder's files (no ~15 read rounds)
            slug, hero = memory.pack_game(user_text)
            g = self.sandbox._camp(slug) if slug and (Path(self.cfg.games_dir) / slug / "PACK.md").is_file() else None
            if g is not None and hero:   # group1: the re-init is code's; the GM writes only the new hero + the opening
                pack = self._scope = g   # its blocks land in the pack's folder (a bare "STATE.md" path too)
                m.event("pack_claim", ", ".join(worldpack.claim(g, hero)) or "-")
            pf = memory.pack_files(g) if g is not None else ""
            self.sandbox.attached = set(memory.attached(pf))
            prompt = user_text + ("\n\n" + pf if pf else "")
        else:
            use_mem = switch_on(self.cfg.memory) and camp is not None and (camp / "STATE.md").is_file()
            prompt = memory.for_turn(camp, user_text) if use_mem else user_text
        flt = SaveFilter() if self.app else None   # stage 2: the @@SAVE block never reaches the screen
        if self.app:   # the last thing the model reads (after MEMORY/FILES + the move): save in the first reply
            prompt += memory.REMIND
        if self._hint:   # the rewrite attempt: a hidden line, never shown to the player
            prompt += "\n\n" + self._hint
        shown = yield from self._show(self._turn(prompt), flt, guard, user_text)
        errs = self._save_blocks(flt) if flt is not None else []
        nudge = False
        # an existing campaign (or an app-mode setup turn) that saved nothing, or a block with failed saves: one silent
        # commit round (its text is never shown; the retry lists the errors). Never after a provider error (as rust).
        setup = self.app and not play
        # group1: a pack start nudges only while the new hero is missing, and asks for just that (the 12-16 run re-sent
        # every world file in a second 7K-token round); a refused world-file rewrite there is a metrics note, not a retry
        need = worldpack.missing(pack) if pack is not None else None
        if need == [] and errs:
            m.event("save_errors", "; ".join(errs)[:300])
            errs = []
        if not self._failed and not (self._cw.retry and self._cw.refused) and (need or need is None and (errs or (
                (self.sandbox.campaign is not None or setup) and self.sandbox.writes == writes))):
            yield ("status", SAVING)
            nudge = True
            self.sandbox.unstick()
            m.event("nudge", ("missing: " + "; ".join(need) if need else "errors: " + "; ".join(errs) if errs
                              else "nothing saved")[:300])   # why the extra round ran (metrics only)
            text = (memory.APP["pack_nudge"].replace("{missing}", "\n".join("- " + x for x in need))
                    + ("\n" + memory.APP["retry"].replace("{errors}", "\n".join(errs)) if errs else "") if need
                    else memory.APP["retry"].replace("{errors}", "\n".join(errs)) if errs
                    else memory.APP["setup_nudge"] if setup else memory.APP["nudge"] if self.app else COMMIT_NUDGE)
            # content-guard.md: the nudge reply is never shown, but its prose goes through a Watch of its own so the
            # history keeps it cleaned (_scrub), like any model output
            n1, nw = len(self.messages), cguard.Watch(self.sandbox.campaign or self.loaded, self.cfg, text)
            for kind, text in self._turn(text):
                if kind == "delta":
                    prose = flt.feed(text) if flt is not None else text   # only its block is saved
                    nw.pass_("delta", prose) if prose else None
                elif kind in ("mark", "discard"):
                    tail = flt.finish() if flt is not None else ""
                    nw.pass_("delta", tail) if tail else None
                    nw.pass_(kind, "")
                if kind == "error":
                    self._failed = True
                    yield (kind, text)
            if flt is not None:
                tail = flt.finish(self._cut)
                nw.pass_("delta", tail) if tail else None
                errs = self._save_blocks(flt)
            nw.end()
            self._scrub(n1, nw)
        # paid GUI round 1 (engine-fixes-2026-12-15.md): a pack start answered with one plan line + save blocks showed
        # no scene. The campaign is saved now: drop that line, one more round writes the opening (its blocks are saved).
        # Twin: rust Engine::send (the opening round).
        c = self.sandbox.campaign
        if setup and not self._failed and not self._cw.refused and not guard.blocked and c is not None \
                and (c / "STATE.md").is_file() and len(shown.strip()) < memory.APP["opening_min"]:
            m.event("opening", f"the setup reply showed {len(shown.strip())} chars")
            m.event("discard", "")
            yield ("discard", "")   # the plan line goes (the text since the last mark; both UIs start a turn at mark 0)
            shown = yield from self._show(self._turn(memory.APP["opening"]), flt, guard, user_text)
            errs += self._save_blocks(flt)
        if self._p2 is not None and self.sandbox.writes > writes:   # phase2-app-mode.md: the code-owned commit
            try:
                yield from self._app_commit(camp, user_text)
            except Exception as e:   # noqa: BLE001 - the turn is saved; the clock step must not lose it
                yield ("status", pipeline.fill(pipeline.P["bookkeep_error"], {"error": f"{type(e).__name__}: {e}"}))
        if errs:
            yield ("status", self._notice(errs))
        yield from (("status", n) for n in ollamactl.take_notices())   # low-end-phase-CDE.md §D: a model fallback
        self._end_turn(nudge, writes)

    def _records(self, writes: int) -> None:
        """Records (agent-crew.md 2.2): a turn that saved refreshes the typed view (stats, items, skills) the UI reads,
        and every BACKUP_EVERY turns takes a db backup. The docs already hold the turn (each write is committed)."""
        camp = self.sandbox.campaign or self.loaded
        if not store.is_save(camp) or self.sandbox.writes == writes:
            return
        try:
            store.refresh(camp.save)   # phase6-robustness.md: records.apply derived already
            clock.anchor(camp)   # test 1b: the setup / pack-start turn's first header already reads the anchored year
            explore.note_visit(camp)   # B6: the hero's place is visited (fast travel) however the turn moved them
            n = engine_native.state_map(camp).get("last_turn", "")
            store.maybe_backup(camp.save, int("".join(ch for ch in n if ch.isdigit()) or 0))
        except Exception as e:   # noqa: BLE001 - the turn is saved; a stale view must not break play
            self._m.event("records_error", f"{type(e).__name__}: {e}")

    @staticmethod
    def _notice(errs: list[str]) -> str:
        """One status notice for the save errors left at the end of a turn (capped: a status line, not a log)."""
        msg = "; ".join(e.removeprefix("ERROR: ") for e in errs)
        return memory.APP["save_errors"].replace("{errors}", msg[:300] + ("…" if len(msg) > 300 else ""))

    def _end_turn(self, nudge: bool, writes: int) -> None:
        self._records(writes)
        c = self.sandbox.campaign or self.loaded
        self._m.campaign = c.name if c is not None else ""   # tokens.py totals /status by campaign slug
        self._turn_scenes.append(scene_key(self.sandbox.campaign))
        if switch_on(self.cfg.compact):
            compact_native(self.messages, self._turn_starts, self._turn_scenes, self._fmt(), hard=self.app)
        rec = self._m.line(self.cfg, nudge, self.sandbox.writes > writes, self._turn_scenes[-1])
        metrics.write(rec)
        try:   # low-end-phase-CDE.md §C: the auto profile follows this turn's measured speed
            from . import hw
            if hw.live(self.cfg, rec):
                self.set_profile()
        except Exception:  # noqa: BLE001 - adaptation is an extra; never break a turn
            pass

    def set_profile(self) -> None:
        """low-end-phase-CDE.md §C: re-read cfg.local_profile after calibration / live adaptation changed it (between
        turns; the next turn plays the new preset). Twin: rust Engine::set_profile."""
        self._lp = lowend.profile(self.cfg)
        self._b = self._lp["b"] if self._lp else None
        self._single = bool(self._lp and self._lp["single_call"])
        self._pre = ""

    def _show(self, events, flt: SaveFilter | None, guard, user_text: str):
        """Provider events -> what the player sees: the @@SAVE filter, then the leak guard (both twins of the rust
        send_guarded wrapper). Returns the text left on screen (Discard applied); it becomes self._last_scene."""
        m, buf, mark, failed, n0 = self._m, "", 0, False, len(self.messages)
        # content-guard.md: held back to sentence ends, checked, then released (a refusal drops back to the mark)
        for kind, text in self._cw.run(events if flt is None else self._filtered(events, flt)):
            self._check()
            if kind == "error":
                failed = self._failed = True
            if kind == "delta" and guard.blocked:
                continue
            if kind == "delta" and guard.feed(text):
                leakguard.log("output-blocked", request=user_text[:200])
                m.event("discard", "")
                m.event("delta", leakguard.REFUSAL.strip())
                buf = buf[:mark] + leakguard.REFUSAL.strip()
                yield ("discard", "")
                yield ("delta", leakguard.REFUSAL.strip())
                continue
            m.event(kind, text)
            if kind == "mark":
                mark = len(buf)
            elif kind == "discard":
                buf = buf[:mark]
            elif kind == "delta":
                buf += text
            yield (kind, text)
        buf = pipeline.clean_rolls(buf)   # test 1c: roll math never stays in the stored prose (the badge shows it)
        if not failed:   # as rust: a failed call leaves the last scene as it was
            self._last_scene = buf
        self._scrub(n0)
        return buf

    def _scrub(self, n0: int, w=None) -> None:
        """content-guard.md: when the guard refused / faded this turn's output, the history (self.messages from n0: the
        app / tools turn's own assistant messages) keeps what the player saw (the notice, the bridge line), never the
        blocked text. The system prompt and older turns are untouched (the cached prefix stays byte-stable). The crew
        / pipeline paths record the shown text already (no messages appended during _show: a no-op there). w: another
        Watch (the hidden commit nudge's own)."""
        w = w or self._cw
        if not w.hits:
            return
        gone, last = False, None
        for msg in self.messages[n0:]:
            if msg.get("role") != "assistant":
                continue
            c = msg["content"]
            if isinstance(c, str):
                msg["content"], gone = cguard.clean(c, w.shown, gone)
                if not msg["content"] and not msg.get("tool_calls"):
                    msg["content"] = w.shown
                last = (msg, None)
                continue
            out = []
            for b in c:   # Anthropic blocks (SDK objects or dicts) / Converse {"text": ...} parts
                d = b if isinstance(b, dict) else {"type": getattr(b, "type", None), "text": getattr(b, "text", None)}
                if d.get("type") in ("text", None) and isinstance(d.get("text"), str):
                    t, gone = cguard.clean(d["text"], w.shown, gone)
                    if t:
                        out.append({"type": "text", "text": t} if d.get("type") == "text" else {"text": t})
                else:
                    out.append(b)
            msg["content"] = out or ([{"text": w.shown}] if self._use_converse else [{"type": "text", "text": w.shown}])
            last = (msg, out)
        if w.refused and not gone and last is not None:   # the classifier refused text the code rules pass
            msg, out = last
            msg["content"] = w.shown if out is None else (
                ([{"text": w.shown}] if self._use_converse else [{"type": "text", "text": w.shown}])
                + [b for b in out if not (isinstance(b, dict) and "text" in b)])

    def _filtered(self, events, flt: SaveFilter):
        """The @@SAVE stream filter over provider events; held text that turned out to be prose is shown at the
        message end. The turn's last message carries the provider's token-limit stop (self._cut)."""
        for kind, text in events:
            if kind == "delta":
                text = flt.feed(text)
                if not text:
                    continue
            elif kind in ("mark", "discard"):
                tail = flt.finish()
                if tail:
                    yield ("delta", tail)
            yield (kind, text)
        tail = flt.finish(self._cut)
        if tail:
            yield ("delta", tail)

    # ------------------------------------------------------------ stage 4: the three-role pipeline
    def _role_rules(self, role: str, extra: tuple = ()) -> str:
        """The role's rules parts (pipeline.json) from the Sandbox (reduced map on custom endpoints), except s5:
        NARRATE always gets the FULL narration rules (user decision 2026-11-20). `extra` goes right after begin."""
        if self._lp:   # the rules (and the dial) are in the shared prefix: only the role's own extras stay
            return situation.prompt_lines() if role == "plan" else ""
        ps = crew.C["roles"][role]["parts"] if role in crew.C["roles"] else pipeline.parts(role)
        ps = ps[:1] + list(extra) + ps[1:]
        dial = self._dial if role in DIAL_ROLES else ""
        if role == "plan":   # situational-difficulty.md: the Director's prep tag + no double counting
            dial = "\n\n".join(x for x in (dial, situation.prompt_lines()) if x)
        return "\n\n".join(t for t in [*(self._part_text(p) for p in ps), dial] if t)

    def _part_text(self, p: str) -> str:
        """One rules part: s5 = the full narration rules; "<file>#<section>" = that one section when this session's map
        carries it (token-cuts.md cut 2, the NPC agents' actor-lite rules), else ""; any other = the stage bundle."""
        if p == "s5":
            return self._s5_full
        if "#" in p:
            return self.sandbox.sections[p]["text"] if p in self.sandbox.allowed and p in self.sandbox.sections else ""
        return self.sandbox.stage_text(p)

    def _prefix(self, camp) -> str:
        """low-end-phase-AB.md: the shared prefix for this campaign: rules sections in prefix_parts order (s5 = the
        full narration rules, as NARRATE gets them), CAMPAIGN.md lines, the consequence dial."""
        secs, seen = [], set()
        for part in lowend.D["prefix_parts"]:
            if part == "s5":
                pairs = [(("s5", i), t) for i, t in enumerate(self._s5_secs)]
            else:
                pairs = [(i, self.sandbox.sections[i]["text"]) for i in self.sandbox.stages.get(part, [])]
            for i, t in pairs:
                if i not in seen:
                    seen.add(i)
                    secs.append(t)
        try:
            camp_text = (camp / "CAMPAIGN.md").read_text(encoding="utf-8", errors="replace")
        except OSError:
            camp_text = ""
        # + the expressive pack's style examples (stable per campaign: still cached; "" while a placeholder)
        return lowend.prefix(secs, camp_text, self._dial, self._b) + expressive.style(camp_text)

    def _menu(self, camp, plan: dict | None = None, smith_tags: bool = False) -> str:
        """The Phase 3 request menu: the parts that fit the budget (a local profile's, else lowend.json api_menu:
        token-cuts.md cut 4), the ops part always, the others most relevant first (the move, the cast, the place and,
        once there is one, the Director's plan). smith_tags (crew medium / full): the Skill-smith tags bare skills in
        the idle wave, so the tag rules leave the menu unless a rank-up asks for skill_evolve (cut 4's Smith half)."""
        want = self._want | (lowend.words(pipeline._dumps(plan)) if plan else set())
        parts = phase3_parts(camp)
        if smith_tags and not LADDER_ASK[0]:
            lt = ladder.prompt_text()
            parts = [x for x in parts if x != lt]
        if self._b:   # a local profile: its own small budget, as before
            return "\n".join(lowend.pick(parts, self._b["menu"], want, 1))
        # token-cuts.md cut 4 + the user's balance: a safety net first (ops, rewards, skills, combat, every part an op
        # of the last 3 Phase 3 commits names), then the others by relevance while they fit api_menu
        must = menu_must(parts)
        room = lowend.D["api_menu"] - sum(len(p) + 1 for p, m in zip(parts, must) if m)
        rest = [p for p, m in zip(parts, must) if not m]
        chosen = iter(lowend.pick(rest, room, want) if room > 0 else [])
        nxt = next(chosen, None)
        out = []
        for p, m in zip(parts, must):
            if m:
                out.append(p)
            elif p is nxt:
                out.append(p)
                nxt = next(chosen, None)
        return "\n".join(out)

    def _last_cap(self) -> int:
        return self._b["last_scene"] if self._b else pipeline.P["last_scene_cap"]

    def _apply_dial(self, camp) -> None:
        """consequence-dial.md: the campaign's CAMPAIGN.md `difficulty` -> self._level (difficulty.apply before the
        dice) + self._dial (prompt_lines: the Director / Scene Writer roles and the single-GM play prompt)."""
        has = camp is not None and (camp / "CAMPAIGN.md").is_file()
        self._level = difficulty.read(camp) if has else difficulty.DEFAULT
        dial = difficulty.prompt_lines(self._level) if has else ""
        if dial == self._dial:
            return
        self._dial = dial
        if not self.app:
            self.system = self._classic + ("\n\n" + dial if dial else "")
        elif self._phase == "play":
            self.system = self._app_system("play")
        else:
            return
        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0] = {"role": "system", "content": self.system}

    def _rng(self, camp: Path) -> tuple[int, int, str]:
        """(seed, cursor, bad): seed_from(CAMPAIGN rng_seed), STATE rng_cursor. No rng_seed -> seed_from(campaign
        slug); no / non-ascii-digit rng_cursor -> 0; one above RNG_MAX -> 0 and `bad` = the value (a notice)."""
        def field(name: str, key: str) -> str:
            try:
                return looks.fields_of((camp / name).read_text(encoding="utf-8", errors="replace")).get(key, "").strip()
            except OSError:
                return ""
        cur = field("STATE.md", "rng_cursor")
        digits = cur.lstrip("0") or "0"
        n = int(digits) if cur.isascii() and cur.isdigit() and len(digits) <= 7 else 0
        bad = cur[:20] if cur.isascii() and cur.isdigit() and (len(digits) > 7 or n > RNG_MAX) else ""
        return pipeline.seed_from(field("CAMPAIGN.md", "rng_seed") or camp.name), (0 if bad else n), bad

    def _pipeline(self, user_text: str, camp: Path, flt: SaveFilter, guard):
        """PLAN (hidden) -> app dice -> NARRATE (streamed, shown) -> BOOKKEEP (after the scene; its @@SAVE block is
        saved, never shown). Returns False when the plan stayed bad after one repair (nothing shown: the caller runs
        the turn in app mode). The caller's worker runs this off the UI thread, so BOOKKEEP is the background step:
        the app keeps input disabled under SAVING until send() ends, so the next turn always waits for it."""
        m, P = self._m, pipeline.P
        full = memory.for_turn(camp, user_text, switch_on(self.cfg.memory), True, self._b)
        files = full[:-len(user_text)].rstrip() if full != user_text and full.endswith(user_text) else ""
        last = self._last_scene.strip()[-self._last_cap():]
        mem = (pipeline.fill(P["last_scene"], {"scene": last}) + "\n\n" + files).strip() if last else files
        n_turn = records.next_turn(camp, engine_native.state_map(camp))[0]   # this turn's number (dice ledger)
        facts, due = self._code_prep(camp)
        prep = self._take_prep(camp, n_turn)   # referee.md: the last commit's nudges + correction (no idle wave here)
        # test 1c: an NPC the hero never met is named by role only in what the narrator reads (no cutaway leak)
        notes = crew.prep_text(prep, due)
        told = referee.mask_unmet(camp, crew.scope_text(camp, notes), user_text + "\n" + last)   # the narrator's
        notes = referee.mask_unmet(camp, notes, user_text + "\n" + last)
        mem = "\n\n".join(x for x in (mem, notes, facts) if x)
        try:
            # ---- PLAN
            t0 = time.monotonic()
            metrics.role("plan")
            yield ("status", PREPARING)
            first_load = self.loaded is not None and len(self._turn_starts) == 1
            msgs = pipeline.build_messages("plan", self._role_rules("plan", ("resume",) if first_load else ()),
                                           player=user_text, memory=_plan_mem(camp, mem))
            text = _drain(self._once(msgs, schema=True))
            plan, err = pipeline.parse_plan(text, m.plan_fixed)
            if plan is None:
                m.repair, m.plan_error = True, err
                msgs += [{"role": "assistant", "content": text or EMPTY},
                         {"role": "user", "content": pipeline.repair_prompt(text, err)}]
                plan, err = pipeline.parse_plan(_drain(self._once(msgs, schema=True)), m.plan_fixed)
                if plan is None:
                    m.plan_error += f" | after repair: {err}"
            m.roles["plan"] = time.monotonic() - t0
            if plan is None:
                return False
            # ---- DICE (app code, the skill's Mulberry32 stream)
            seed, cursor, bad = self._rng(camp)
            if bad:
                yield ("status", memory.APP["rng_reset"].replace("{cursor}", bad))
            outs, sit = self._dice(plan, camp, seed, cursor)
            # ---- NARRATE (the only call the player sees)
            t0 = time.monotonic()
            metrics.role("narrate")
            yield ("status", WRITING)
            m.event("mark", "")
            yield ("mark", "")
            yield from _say(prep)
            nmem = mem   # recall-upgrades.md: the plan's `recall` terms re-run the MEMORY facts for the narrator
            if plan.get("recall") and files:
                f2 = memory.for_turn(camp, user_text, switch_on(self.cfg.memory), True, self._b, plan["recall"])
                nmem = mem.replace(files, f2[:-len(user_text)].rstrip() if f2.endswith(user_text) else files, 1)
            nmem = nmem.replace(notes, told, 1) if notes else nmem
            # test 1c: the 1b briefs + checks here too (a recall question's facts; the scene checks + ONE repair)
            h0 = hud.read(camp)
            names = [n for _, n in crew.cast(camp, h0, user_text + "\n" + self._last_scene, user_text)]
            msgs = pipeline.build_messages("narrate", self._role_rules("narrate"), player=user_text,
                                           memory="\n\n".join(x for x in (crew.focus_text(camp, user_text).strip(), crew.no_secret_file(nmem),
                                                                          sit) if x), plan=crew.scope_plan(camp, plan), outcomes=crew.scope_plan(camp, outs))
            if crew.length_note(self.cfg):
                msgs[0]["content"] += "\n\n" + crew.length_note(self.cfg)
            scene = yield from self._show(self._once(msgs), flt, guard, user_text)
            flt.finish()
            scene = yield from self._scene_fix(msgs, scene, flt, guard, user_text, prep, h0.get("hero", ""), names,
                                               last=last)
            flt.blocks.clear()   # a save block NARRATE wrote anyway is never shown and never saved: BOOKKEEP owns saving
            flt.cuts.clear()
            m.roles["narrate"] = time.monotonic() - t0
        except Exception as e:  # surface API/auth errors to the UI, don't crash
            yield ("error", f"{type(e).__name__}: {e}")
            self._record(user_text, STUCK)   # keeps user/assistant alternation for later turns
            return True
        saved: list[str] = []
        if scene.strip() and not guard.blocked and not self._cw.refused:
            # ---- BOOKKEEP (after the scene is on screen; never shown)
            t0 = time.monotonic()
            metrics.role("bookkeep")
            yield ("status", SAVING)
            try:
                p3: list = []   # Phase 3 requests: the latest block's trailing @@CHANGES list

                def blk(t: str):
                    t, ch = take_changes(t)
                    if ch:
                        p3[:] = ch
                    return parse_block(t, self._cut)

                keep = (needs.values(camp), needs._seen(needs._st(camp)))   # code-owned: BOOKKEEP never moves them
                msgs = pipeline.build_messages("bookkeep", self._role_rules("bookkeep"), player=user_text,
                                               memory="\n\n".join(x for x in (files, facts, self._menu(camp, plan)) if x),
                                               plan=plan,
                                               outcomes=outs, scene=scene, rng=pipeline.rng_note(cursor, self._ledger))
                text = _drain(self._once(msgs))
                got, dropped = blk(text)
                if not got and not dropped:   # one app-mode nudge on the bookkeep conversation
                    msgs += [{"role": "assistant", "content": text or EMPTY},
                             {"role": "user", "content": memory.APP["nudge"]}]
                    text = _drain(self._once(msgs))
                    got, dropped = blk(text)
                if got or dropped:
                    pre = referee.tracks(camp)   # phase5 gap 6: the referee judges what BOOKKEEP writes
                    got, refused = self._guard_files(camp, got)
                    saved, errs = self._save(got, dropped)
                    errs = refused + errs
                    if errs:   # one retry that lists what failed
                        msgs += [{"role": "assistant", "content": text or EMPTY},
                                 {"role": "user", "content": memory.APP["retry"].replace("{errors}", "\n".join(errs))}]
                        got, dropped = blk(_drain(self._once(msgs)))
                        got, refused = self._guard_files(camp, got)
                        ok, errs = self._save(got, dropped)
                        errs = refused + errs
                        saved += ok
                    if errs:
                        yield ("status", self._notice(errs))
                    if saved:   # the app owns the dice stream: STATE rng_cursor = where this turn's draws ended
                        self._patch_rng(camp, cursor + pipeline.drawn(self._ledger))
                        diceledger.append(camp, seed, n_turn, cursor, self._ledger)   # fair-dice-ledger.md: committed rolls
                        _rep, shown = self._commit2(camp, plan, user_text, p3, {}, turn_file=False, keep=keep,
                                                    seen=_seen_view(camp, pre, saved))
                        if shown:
                            yield ("delta", "\n\n" + _shown_md(shown))
                        self._fill_world(camp, n_turn, metrics.Turn())
                        self._fill_phase3(camp, n_turn, metrics.Turn())
                else:
                    yield ("status", pipeline.fill(P["bookkeep_error"], {"error": "no save block"}))
            except Exception as e:
                yield ("status", pipeline.fill(P["bookkeep_error"], {"error": f"{type(e).__name__}: {e}"}))
            m.roles["bookkeep"] = time.monotonic() - t0
        else:   # nothing the player saw to save (an empty scene, or the leak guard withheld it)
            yield ("status", memory.APP["no_scene"])
        # the main conversation keeps a small, coherent record: the player's words + the scene (+ what was saved)
        record = scene + ("\n\n" + pipeline.fill(P["saved"], {"paths": ", ".join(saved)}) if saved else "")
        self._record(user_text, record)
        return True

    def _crew(self, user_text: str, camp, flt: SaveFilter, guard):
        """agent-crew.md 2.4. WAVE 1 in parallel: the Director (pipeline's PLAN role) + the cast (one agent per NPC in
        the scene on the full crew, one for all on medium, none on small) -> app dice -> the Scene Writer streams the
        scene and ends it with a hidden @@CHANGES list -> Records applies it (one transaction, turn file by code).
        Returns False when the plan stayed bad after one repair (nothing shown: the caller runs the turn in app mode)."""
        from concurrent.futures import ThreadPoolExecutor
        m, P, size = self._m, pipeline.P, crew.size(self.cfg)
        if self._single:   # low-end-phase-AB.md: one call; the idle wave counts heart turns only (code)
            size = "small"
        m.crew = "single" if self._single else size
        full = memory.for_turn(camp, user_text, switch_on(self.cfg.memory), True, self._b)
        files = full[:-len(user_text)].rstrip() if full != user_text and full.endswith(user_text) else ""
        last = self._last_scene.strip()[-self._last_cap():]
        mem = (pipeline.fill(P["last_scene"], {"scene": last}) + "\n\n" + files).strip() if last else files
        # what the idle wave prepared while the player read (world, due events, a heart beat, director pushes)
        h0 = hud.read(camp)
        n_next = records.next_turn(camp, engine_native.state_map(camp))[0]
        prep = self._take_prep(camp, n_next)
        facts, _due = self._code_prep(camp)
        ev = crew.due_events(camp, n_next, mark=False)   # fired by the commit; an app-mode fallback hands them on
        self._fire["event"] += [e[0] for e in ev]
        self._due[:0] = ev
        # test 1c: an NPC the hero never met is named by role only in what the narrator reads (no cutaway leak)
        notes, seen = crew.prep_text(prep, self._due), user_text + "\n" + last
        prepared = "\n\n".join(x for x in (referee.mask_unmet(camp, notes, seen), facts) if x)
        told = "\n\n".join(x for x in (referee.mask_unmet(camp, crew.scope_text(camp, notes), seen),
                                       crew.scope_text(camp, facts)) if x)   # the Scene Writer's
        if prepared:
            mem = (mem + "\n\n" + prepared).strip()
        try:
            yield ("status", PREPARING)
            first_load = self.loaded is not None and len(self._turn_starts) == 1
            plan_msgs = pipeline.build_messages("plan", self._role_rules("plan", ("resume",) if first_load else ()),
                                                player=user_text, memory=_plan_mem(camp, mem))
            people = crew.cast(camp, h0, user_text + "\n" + self._last_scene, user_text)
            inputs = [ghost.agent_input(camp, nid) if nid.startswith(ghost.D["id_prefix"]) and ghost.ghost(camp, nid)
                      else crew.npc_inputs(camp, nid, name) for nid, name in people]   # a ghost: its own agenda
            if self._b:   # a local profile: fewer NPCs, shorter cards (+ expressive: the VOICE line first, in budget)
                inputs = [dict(i, card=lowend._cap(expressive.voiced(i), self._b["card"])) for i in inputs[:self._b["cast"]]]
            ex = {"text": "", "inputs": inputs}   # expressive pack (profile only): the Director's reply, the cast
            psch = True
            if self._lp:   # expressive pack: the Director's REQUIRED feelings / hook / sensory / choices
                plan_msgs[1]["content"] += "\n\n" + expressive.director_text(inputs)
                psch = ("turn_plan", expressive.schema(pipeline.SCHEMA))
            single_changes: list | None = None
            if self._single:
                whyview.record(camp, n_next, user_text, inputs, switch_on(self.cfg.memory))
                plan, intents, outs, seed, cursor, scene, msgs, single_changes = yield from self._single_turn(
                    user_text, camp, flt, guard, last, prepared, prep, inputs)
                self._intents, self._present = intents, [i for i, _ in people]
                # test 1c: the 1b scene checks + ONE repair on the single call too (its changes field stays)
                scene = yield from self._scene_fix(msgs, scene, flt, guard, user_text, prep, h0.get("hero", ""),
                                                   [n for _, n in people], [i["id"] for i in inputs],
                                                   ["dice"] if self._clash else [], last=last)
            else:
                npc_rules = self._role_rules("npc") if inputs else ""   # token-cuts.md cut 1: a stable system
                # wave 1 runs beside the Director: the last plan's `dramatic` lifts the NPC reply cap (120 -> 300)
                dram = lambda f: "\n\n".join(x for x in (crew.C["npc_dramatic"] if self._dramatic else "", f) if x)  # noqa: E731

                def timed(role, fn):
                    def run():
                        t0 = time.monotonic()
                        metrics.role(role)
                        try:
                            return fn()
                        finally:
                            m.roles[role] = time.monotonic() - t0
                    return run

                def director():
                    text = ex["text"] = _drain(self._once(plan_msgs, schema=psch))
                    plan, err = pipeline.parse_plan(text, m.plan_fixed)
                    if plan is None:
                        m.repair, m.plan_error = True, err
                        msgs = plan_msgs + [{"role": "assistant", "content": text or EMPTY},
                                            {"role": "user", "content": pipeline.repair_prompt(text, err)}]
                        ex["text"] = _drain(self._once(msgs, schema=psch))
                        plan, err = pipeline.parse_plan(ex["text"], m.plan_fixed)
                        if plan is None:
                            m.plan_error += f" | after repair: {err}"
                    return plan

                def one(inp):
                    msgs = crew.npc_messages(npc_rules, user_text, self._last_scene, inp,
                                             dram(crew.npc_facts(facts, [(inp["id"], inp["name"])])), self._dramatic)
                    return crew.scope_secrets(camp, crew.parse_npc(
                        _drain(self._once(msgs, schema=("npc_intent", crew.C["npc_schema"]))), inp["id"]))

                def group():
                    msgs = crew.cast_messages(npc_rules, user_text, self._last_scene, inputs,
                                              dram(crew.npc_facts(facts, [(i["id"], i["name"]) for i in inputs])),
                                              self._dramatic)
                    return crew.parse_cast(_drain(self._once(msgs, schema=("cast", crew.CAST_SCHEMA))),
                                           [i["id"] for i in inputs])

                if size == "small":
                    inputs = []
                whyview.record(camp, n_next, user_text, inputs, switch_on(self.cfg.memory))   # recall-why-view.md
                jobs = [timed("director", director)]
                if inputs and size == "full":
                    jobs += [timed(f"npc:{i['id'].split(':', 1)[1]}", lambda i=i: one(i)) for i in inputs]
                elif inputs and size == "medium":
                    jobs.append(timed("cast", group))
                with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
                    futs = [pool.submit(j) for j in jobs]
                    got = []
                    for k, f in enumerate(futs):
                        try:
                            got.append(f.result())
                        except Exception as e:   # one NPC agent failing never stops the turn (the Director's does)
                            if k == 0:
                                raise
                            m.event("npc_error", f"{type(e).__name__}: {e}")
                            got.append(None)
                plan = got[0]
                self._dramatic = bool(plan and plan.get("dramatic"))
                if plan is None:
                    return False
                intents = [x for r in got[1:] for x in (r if isinstance(r, list) else [r]) if x]
                self._intents, self._present = intents, [i for i, _ in people]   # referee: dead actors, fact leaks
                # ---- DICE (app code)
                seed, cursor, bad = self._rng(camp)
                if bad:
                    yield ("status", memory.APP["rng_reset"].replace("{cursor}", bad))
                outs, sit = self._dice(plan, camp, seed, cursor)
                # ---- SCENE (the only call the player sees) + its hidden @@CHANGES list
                t0 = time.monotonic()
                yield ("status", WRITING)
                m.event("mark", "")
                yield ("mark", "")
                yield from _say(prep)   # referee.md must-fix 3: last turn's in-story correction, the first narrator line
                metrics.role("scene")
                sfull = memory.for_turn(camp, user_text, switch_on(self.cfg.memory), "scene_files", self._b,
                                        plan.get("recall"))   # recall-upgrades.md: the Director's recall terms
                sfiles = sfull[:-len(user_text)].rstrip() if sfull != user_text and sfull.endswith(user_text) else ""
                smem = "\n\n".join(x for x in ((pipeline.fill(P["last_scene"], {"scene": last}) if last else ""), sfiles,
                                                told, sit, self._menu(camp, plan, size in ("medium", "full"))) if x)
                splan, slen = plan, crew.length_note(self.cfg)
                if self._lp:   # expressive pack: the plan's fields (code-defaulted) + what the scene must deliver
                    fields, ex["notes"] = expressive.fill(lowend.first_object(ex["text"])[0],
                                                          [(i["id"], i["name"]) for i in ex["inputs"]])
                    splan = dict(plan, **fields)
                    slen = "\n\n".join(x for x in (slen, expressive.scene_text(ex["inputs"])) if x)
                # full-3: the Director read GM_SECRET; the Scene Writer gets its plan without a hidden fact (scope_plan)
                msgs = crew.scene_messages(self._role_rules("scene"), user_text, crew.scope_plan(camp, splan),
                                           crew.scope_intents(camp, intents), crew.scope_plan(camp, outs),   # 12-25: a roll's stakes named the culprit
                                          
                                           smem, crew.tables(camp), slen,
                                           crew.focus_text(camp, user_text))   # test 1b: a recall question's facts
                scene = yield from self._show(self._once(msgs), flt, guard, user_text)
                flt.finish(self._cut)
                scene = yield from self._scene_fix(msgs, scene, flt, guard, user_text, prep, h0.get("hero", ""),
                                                   [n for _, n in people], last=last)
                m.roles["scene"] = time.monotonic() - t0
                if self._lp:
                    m.expressive = dict(expressive.check(scene), filled=ex["notes"][:20])
        except Exception as e:  # surface API/auth errors to the UI, don't crash
            yield ("error", f"{type(e).__name__}: {e}")
            self._record(user_text, STUCK)
            return True
        blocks = [b for b in flt.blocks if records.CHANGES_MARK in b]
        flt.blocks.clear()
        flt.cuts.clear()
        note = ""
        if scene.strip() and not guard.blocked and not self._cw.refused:
            yield ("status", SAVING)
            t0 = time.monotonic()
            try:
                changes, err = records.parse_changes(blocks[-1]) if blocks else ([], "missing")
                if single_changes is not None:   # the single call: its changes field (code repaired it; no re-ask)
                    changes, err = single_changes, ""
                if err:   # one hidden repair: ask for just the list
                    m.repair = True
                    metrics.role("repair")
                    ask = crew.C["changes_missing"] if err == "missing" else \
                        pipeline.fill(crew.C["changes_repair"], {"error": err})
                    said = (scene + "\n" + (blocks[-1] if blocks else "")).strip() or EMPTY
                    text = _drain(self._once(msgs + [{"role": "assistant", "content": said},
                                                     {"role": "user", "content": ask}]))
                    i = text.find(records.CHANGES_MARK)
                    changes, err = records.parse_changes(text[i:] if i >= 0 else text)
                    if err:
                        changes = []
                        yield ("status", pipeline.fill(P["bookkeep_error"], {"error": err}))
                gap = "" if m.repair else backstop.body_gap(scene, changes)
                if gap:   # full-test: a mark / mutation shown but not sent -> the one hidden repair (keeps the list on a bad reply)
                    m.repair = True
                    metrics.role("repair")
                    text = _drain(self._once(msgs + [{"role": "assistant", "content": scene.strip() or EMPTY},
                                                     {"role": "user", "content": pipeline.fill(crew.C["changes_repair"], {"error": gap})}]))
                    i = text.find(records.CHANGES_MARK)
                    fixed, e2 = records.parse_changes(text[i:] if i >= 0 else text)
                    changes = changes if e2 else fixed
                ctx = {"player_input": user_text, "intent": plan.get("intent", ""), "mode": plan.get("mode", "PLAY"),
                       "authorized_scope": plan.get("scope", ""), "rolls": crew.rolls_for_records(outs),
                       "rng_cursor": cursor + pipeline.drawn(self._ledger), "scene": scene, "ledger": self._ledger}
                # phase6-robustness.md: the turn, its agendas and its dice ledger rows commit together (one tx)
                with camp.save.tx() if store.is_save(camp) else contextlib.nullcontext():
                    rep, shown = self._commit2(camp, plan, user_text, list((prep.get("heart") or {}).get("changes") or [])
                                               + changes + crew.pronoun_changes(camp, intents, changes), ctx)
                    crew.save_agendas(camp, intents, rep["turn"])
                if shown:
                    yield ("delta", "\n\n" + _shown_md(shown))
                moved = hud.read(camp).get("position_raw") != h0.get("position_raw")
                self._idle_thread = threading.Thread(
                    target=self._idle_wave, args=(camp, rep["turn"], size, moved, [i for i, _ in people], scene),
                    daemon=True)
                self._idle_thread.start()
                self.sandbox.writes += 1   # the turn is committed (metrics `saved`, the Records refresh)
                m.block_files = len(rep["applied"])
                for req, why in rep["rejected"]:
                    m.event("rejected", f"{why}: {req[:200]}")
                note = crew.saved_note(rep)
            except Exception as e:
                yield ("status", pipeline.fill(P["bookkeep_error"], {"error": f"{type(e).__name__}: {e}"}))
            m.roles["records"] = time.monotonic() - t0
        else:
            yield ("status", memory.APP["no_scene"])
        self._record(user_text, scene + ("\n\n" + note if note else ""))
        return True

    def _scene_fix(self, msgs: list, scene: str, flt: SaveFilter, guard, user_text: str, prep: dict, hero: str,
                   names: list[str], single_ids: list[str] | None = None, extra: list[str] = (), last: str = ""):
        """test 1b: code checks the Scene Writer's draft (crew.scene_faults: fragments, the move ignored, the hero in
        third person). A bad draft gets ONE hidden repair ask (the draft + a short fix list); the better draft stays on
        screen (a better repair replaces the shown text). -> the scene left on screen. Metrics: scene_fix.
        First, a paragraph copied from the last scene goes (crew.drop_copied; paid run 12-16). Twin: rust Engine::scene_fix."""
        if not scene.strip() or guard.blocked or self._cw.refused or self._failed:
            return scene
        tidy = crew.drop_copied(scene, last)
        if tidy.strip() and tidy != scene:   # the scene on screen loses the copy (as the dice sync re-shows it)
            self._m.event("copied", f"{len(scene) - len(tidy)} chars")
            self._m.event("discard", "")
            yield ("discard", "")
            yield from _say(prep)
            scene = yield from self._show(iter([("delta", tidy)]), flt, guard, user_text)
            flt.finish(self._cut)
        f1 = crew.scene_faults(scene, user_text, hero, names) + list(extra)
        if not f1:
            return scene
        self._m.scene_fix = fx = {"faults": f1}
        yield ("status", crew.C["scene_fix_status"])
        blk = next((b for b in reversed(flt.blocks) if records.CHANGES_MARK in b), "")
        metrics.role("scene_fix")
        try:
            raw = _drain(self._once(msgs + [{"role": "assistant", "content": (scene + "\n" + blk).strip()},
                                            {"role": "user", "content": crew.fix_prompt(f1, user_text)}]))
        except Exception as e:   # noqa: BLE001 - the first draft is on screen and complete: keep it
            fx.update(kept="first", error=f"{type(e).__name__}: {e}")
            return scene
        if single_ids is not None and raw.lstrip().startswith("{"):   # the single call answered in its JSON shape again
            raw = lowend.parse_single(raw, single_ids)["story"]
        i = raw.find(records.CHANGES_MARK)
        prose = raw[:i] if i >= 0 else raw
        if single_ids is not None:   # the repair's roll tags obey the code dice too
            prose = pipeline.sync_rolls(prose, self._outs)[0]
            raw = prose + ("\n" + raw[i:] if i >= 0 else "")
        fx["after"] = f2 = crew.scene_faults(prose, user_text, hero, names)
        # a repair that talks about the instructions is never the scene, even with fewer other faults
        if not prose.strip() or "meta" in f2 or (len(f2), crew.short_lines(prose)) >= (len(f1), crew.short_lines(scene)):
            fx["kept"] = "first"
            return scene
        fx["kept"] = "repair"
        self._m.event("discard", "")
        yield ("discard", "")   # back to the scene's mark: the referee's line again, then the repaired scene
        yield from _say(prep)
        new = yield from self._show(iter([("delta", raw)]), flt, guard, user_text)
        flt.finish(self._cut)
        return new

    def _single_turn(self, user_text: str, camp, flt: SaveFilter, guard, last: str, prepared: str, prep: dict,
                     inputs: list[dict]):
        """low-end-phase-AB.md single call: Director plan + NPC intents + scene in ONE structured reply. Its `story`
        streams to the player as it arrives (lowend.SceneTap); the rest is read after the call: broken JSON is closed
        by code, missing fields get defaults (no re-ask). The app's dice: the model gets the next 2d6 pairs and
        writes the roll lines; the code rolls the plan's checks from the same stream for Records (metrics
        single.dice_miss = code roll lines the story does not hold).
        -> (plan, intents, outcomes, seed, cursor, scene, msgs, changes)."""
        m, P = self._m, pipeline.P
        seed, cursor, bad = self._rng(camp)
        if bad:
            yield ("status", memory.APP["rng_reset"].replace("{cursor}", bad))
        lastf = pipeline.fill(P["last_scene"], {"scene": last}) if last else ""
        # the Scene Writer's files (never GM_SECRET): this call writes what the player reads
        sfull = memory.for_turn(camp, user_text, switch_on(self.cfg.memory), "scene_files", self._b)
        files = sfull[:-len(user_text)].rstrip() if sfull != user_text and sfull.endswith(user_text) else ""
        mem = "\n\n".join(x for x in (crew.focus_text(camp, user_text).strip(), files, prepared, self._menu(camp)) if x)   # test 1c
        msgs = lowend.single_messages(self._role_rules("plan"), user_text, lastf, lowend.cast_text(inputs, self._b),
                                      lowend.dice_offer(seed, cursor), mem, crew.tables(camp), crew.C["ops"],
                                      "\n\n".join(x for x in (crew.length_note(self.cfg), expressive.director_text(inputs, False),
                                                              expressive.scene_text(inputs, False)) if x))
        t0 = time.monotonic()
        metrics.role("single")
        yield ("status", WRITING)
        m.event("mark", "")
        yield ("mark", "")
        yield from _say(prep)
        box = {"tap": lowend.SceneTap(), "text": ""}

        def stream():
            gen = self._once(msgs, schema=("single", expressive.schema(lowend.SCHEMA)))
            while True:
                try:
                    kind, v = next(gen)
                except StopIteration as e:
                    box["text"] = e.value or ""
                    return
                if kind == "discard":   # an orphan </think>: what came before was reasoning
                    box["tap"] = lowend.SceneTap()
                    yield (kind, v)
                elif kind == "delta":
                    piece = box["tap"].feed(v)
                    if piece:
                        yield ("delta", piece)
        scene = yield from self._show(stream(), flt, guard, user_text)
        r = lowend.parse_single(box["text"], [i["id"] for i in inputs])
        if not box["tap"].found and r["story"].strip() and not scene.strip():   # no JSON story: show what there is
            scene = yield from self._show(iter([("delta", r["story"])]), flt, guard, user_text)
        flt.finish(self._cut)
        plan = r["plan"]
        outs, _sit = self._dice(plan, camp, seed, cursor)
        m.single = {"json": r["json"], "notes": r["notes"][:20],
                    "dice_miss": [pipeline.dice_line(o) for o in outs if pipeline.dice_line(o) not in scene]}
        # the code roll rules: the model's own roll tags (wrong sums on small models) become the code's lines; a tag
        # that narrated the wrong outcome class marks a "dice" fault for the scene fix (self._clash, read by the caller)
        fixed, self._clash = pipeline.sync_rolls(scene, outs)
        self._outs = outs   # _scene_fix syncs its repair the same way
        if fixed != scene.strip():
            m.single["dice_synced"] = True
            self._m.event("discard", "")
            yield ("discard", "")   # back to the scene's mark, then the same scene with the app's roll lines
            yield from _say(prep)
            scene = yield from self._show(iter([("delta", fixed)]), flt, guard, user_text)
            flt.finish(self._cut)
        _f, notes = expressive.fill(lowend.first_object(box["text"])[0], [(i["id"], i["name"]) for i in inputs])
        m.expressive = dict(expressive.check(scene), filled=notes[:20])   # expressive pack: metrics only, no re-ask
        m.roles["single"] = time.monotonic() - t0
        return plan, r["intents"], outs, seed, cursor, scene, msgs, r["changes"]

    def _idle_wave(self, camp, turn: int, size: str, moved: bool, present: list[str], scene: str) -> None:
        """agent-crew.md 2.4 IDLE WAVE, in the background while the player reads. Every result is a prep row for turn
        turn+1 (take_prep drops it if the player was faster). Failures are silent: the next turn simply has less
        preparation. World Runner: off-screen NPCs + scheduled events; Heart: shared-turn scoring (code) and, for a pair
        that is ready, one beat; Director prep: 2-3 pushes (full crew)."""
        from concurrent.futures import ThreadPoolExecutor
        mode, side, nxt = crew.IDLE[size], metrics.Turn(), turn + 1
        last = crew._last(scene, "idle_last_scene_cap")   # token-cuts.md cut 10
        run_world = mode["world"] == "always" or (mode["world"] == "on_move" and moved)
        merged = bool(mode["prep"]) and run_world   # token-cuts.md cut 8: the Director prep rides the World Runner call

        def ask(msgs, name, schema, need=None):
            text = _drain(self._once(msgs, schema=(name, schema), side=side))
            req = set((need or schema)["required"])
            return next((v for v in crew._objects(text) if isinstance(v, dict) and req <= set(v)), None)

        def world():
            st = engine_native.state_map(camp)
            off = crew.offscreen(camp, present)
            if self._b:   # a local profile: fewer off-screen NPCs, shorter cards
                off = [dict(o, card=lowend._cap(o["card"], self._b["card"])) for o in off[:self._b["cast"]]]
            sch = crew.C["world_prep_schema" if merged else "world_schema"]
            v = {"rules": self._role_rules("world_prep" if merged else "world"), "schema": pipeline._dumps(sch),
                 "max": str(crew.IDLE["offscreen_max"]), "horizon": str(crew.IDLE["event_horizon"]),
                 "last_scene": last, "threads": crew.threads_text(camp), "events": crew.events_text(camp, turn),
                 "state": "\n".join(f"{k}: {st[k]}" for k in ("world_date", "position", "scene", "present") if st.get(k)),
                 "offscreen": "\n\n".join(f"{o['name']} ({o['id']}):\n{o['card']}\nAGENDA: {o['agenda']}" for o in off)
                              or "(nobody)"}
            t = crew.C["templates"]["world"]
            system = pipeline.fill(t["system"], v) + ("\n" + crew.C["world_pushes"] if merged else "")
            w = ask([{"role": "system", "content": system},
                     {"role": "user", "content": pipeline.fill(t["user"], v)}], "world", sch, crew.C["world_schema"])
            if w and merged:
                ps = w.pop("pushes", None)
                crew.put_prep(camp, nxt, "director", {"pushes": [str(x) for x in (ps if isinstance(ps, list) else [])][:3]})
            if w:
                crew.schedule(camp, w.get("events"), turn)
                known = {o["id"] for o in off}
                crew.save_agendas(camp, [{"npc": o["npc"].lower(), "wants": "", "does": f"{o.get('does', '')} "
                                          f"(at {o.get('where', '')})", "feels": ""}
                                         for o in w.get("offscreen") or [] if str(o.get("npc", "")).lower() in known], turn)
                crew.put_prep(camp, nxt, "world", w)

        def heart():
            pair = crew.heart_pairs(camp, present, turn, mode["heart"])
            if not pair:
                return
            a, b = pair
            cs = crew.cards(camp)
            card = lambda x: crew._cap(cs.get(x, "") or ("(the hero: see CHARACTER.md)" if x == crew.HERO else ""), 1500)  # noqa: E731
            name = lambda x: "the hero" if x == crew.HERO else crew._name(cs.get(x, ""), x)  # noqa: E731
            (n,), = crew._q(camp, "SELECT turns FROM together WHERE a=? AND b=?", (a, b))
            v = {"schema": pipeline._dumps(crew.C["heart_schema"]),
                 "rating": engine_native.campaign_rating(camp) or "standard",
                 "a": a, "b": b, "a_name": name(a), "b_name": name(b), "a_card": card(a), "b_card": card(b),
                 "between": crew.between(camp, a, b), "together": str(n)}
            t = crew.C["templates"]["heart"]
            hb = ask([{"role": "system", "content": pipeline.fill(t["system"], v)},
                      {"role": "user", "content": pipeline.fill(t["user"], v)}], "heart", crew.C["heart_schema"])
            if hb and hb.get("kind") != "none":
                hb["pair"] = [a, b]
                hb["changes"] = crew.heart_changes(camp, a, b, hb.get("shift") or {}, f"T{nxt:04d}")
                crew.put_prep(camp, nxt, "heart", hb)

        def director_prep():
            v = {"rules": self._role_rules("prep"), "schema": pipeline._dumps(crew.C["prep_schema"]), "last_scene": last,
                 "threads": crew.threads_text(camp), "events": crew.events_text(camp, turn)}
            t = crew.C["templates"]["prep"]
            p = ask([{"role": "system", "content": pipeline.fill(t["system"], v)},
                     {"role": "user", "content": pipeline.fill(t["user"], v)}], "prep", crew.C["prep_schema"])
            if p:
                crew.put_prep(camp, nxt, "director", {"pushes": [str(x) for x in p.get("pushes", [])][:3]})

        # skill-smith.md: the Skill-smith (ONE call, <= 3 jobs, its tier's kinds) and the Institution writer (only when a
        # trial named an institution this turn); single = neither (code names / templates). Planned here (code only).
        tier = "single" if self._single else size
        sjobs = smith.jobs(camp, tier) if store.is_save(camp) else []
        cm = engine_native.state_map(camp, "CAMPAIGN.md") if (camp / "CAMPAIGN.md").is_file() else {}
        genre = f"{cm.get('genre_lens', '')} {cm.get('genre', '')}".strip()
        ot = trials.open_trial(camp) if store.is_save(camp) else None
        if ot and ot.get("institution") and not institution.get(camp, ot["institution"]):   # a trial's new institution
            institution.institution(camp, ot["institution"], ot.get("kind", ""), genre)   # the code template, at once
        pend = institution.pending(camp) if tier != "single" and store.is_save(camp) else []

        def json_ask(msgs, name, schema, keep):   # one structured ask + one retry with keep's errors
            for _ in range(2):
                text = _drain(self._once(msgs, schema=(name, schema), side=side))
                errs = keep(next((v for v in crew._objects(text) if isinstance(v, dict)), None))
                if not errs:
                    return
                msgs = msgs + [{"role": "assistant", "content": text or EMPTY}, {"role": "user", "content": pipeline.fill(
                    world.D["fill_retry"], {"errors": "\n".join(errs)})}]

        def smith_job():
            left, lines = list(sjobs), []

            def keep(reply):
                nonlocal left
                r = smith.keep(camp, left, reply, turn)
                if r["ops"]:   # tags of bare skills: code-made rows, applied to the current turn (no new turn file)
                    records.apply(camp, r["ops"], {"mode": "SMITH"}, turn_file=False)
                lines.extend(smith.renamed_lines(r["renamed"]))
                bad = {e.split(":", 1)[0] for e in r["errors"]}
                left = [j for j in left if j["id"] in bad]
                return r["errors"]
            json_ask(smith.messages(camp, sjobs), "smith", smith.S["schema"], keep)
            if lines:   # a story-safe rename note for the Director
                crew.put_prep(camp, nxt, "smith", {"lines": lines})

        def institution_job():
            for rec in pend:
                json_ask(institution.messages(camp, rec, genre, engine_native.state_map(camp).get("position", "")),
                         "institution", institution.I["schema"], lambda reply, rec=rec: institution.keep(camp, rec, reply))

        def roled(name, fn):   # calls[].role of each idle job (metrics idle_calls)
            def run():
                metrics.role(name)
                return fn()
            return run
        spent = int(bool(sjobs) and size == "small")   # small: the Smith takes the wave budget's one slot first
        jobs = [roled("heart", heart), roled("fill", lambda: self._fill_world(camp, turn, side)),   # era-world.md
                roled("fill", lambda: self._fill_phase3(camp, turn, side, spent))]   # a merchant here / the quest giver
        if sjobs:
            jobs.append(roled("smith", smith_job))
        if pend:
            jobs.append(roled("institution", institution_job))
        if run_world:
            jobs.append(roled("world", world))
        if mode["prep"] and not merged:
            jobs.append(roled("prep", director_prep))
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            for f in [pool.submit(j) for j in jobs]:
                try:
                    f.result()
                except Exception:   # noqa: BLE001 - the idle wave is optional preparation; never break play
                    pass
        metrics.stash_idle(side.calls or side.tok_calls)   # Ollama timings, else the API calls' tokens   # the next turn's metrics line carries them (idle_calls)

    # ------------------------------------------------------------ Phase 2: code clock, needs, practice, world, situation
    def _code_prep(self, camp) -> tuple[str, list[tuple]]:
        """Before the Director: anchor an existing save's clock on the date it shows (once, code-clock-2a.md), fire the
        timed events whose minute has come (-> the Director prep), and build the CODE FACTS block (showing a needs
        stage there IS its warning). -> (facts, due [(id, place, who, what)]). The turn's fired events are kept in
        self._due too: a crew / pipeline turn that falls back to app mode still hands them to the single GM. Once per
        turn (phase6-update-audit.md #3): the fallback's second call gets the same facts (the drained P3 notes too)."""
        if self._cp is not None:
            return self._cp
        clock.anchor(camp)
        self._fill_room(camp)   # /enter into a stub room: its contents exist before anyone describes it
        due = [(i, p, w, x) for i, _a, p, w, x in clock.events_due(camp, clock.now(camp), mark=False)]
        self._fire["timed"] += [d[0] for d in due]   # fired by the commit (a failed turn leaves them for the retry)
        self._due += due
        facts = clock.code_facts(camp)
        if P3_NOTES:   # what code did with the last turn's Phase 3 requests (clamps, refusals, expiries)
            facts += "\n" + "\n".join(n if n.startswith("- ") else "- " + n for n in P3_NOTES)
            P3_NOTES.clear()
        if self._b:   # a local profile: the head + time line, then the lines that matter for this move, while they fit
            facts = lowend.pick_lines(facts, self._b["facts"], self._want, 2)
        pl = trade.price_lines(camp, self._move) if store.is_save(camp) else ""   # a ware named in the move: the code price
        if pl:
            facts += "\n" + pl
        if pipeline.is_recall(self._move):   # paid GUI round 1: answered from the save, never a hazy roll (_dice)
            facts += "\n" + pipeline.P["recall"]["fact"]
        self._cp = (facts, due)
        return self._cp

    def _take_prep(self, camp, turn: int) -> dict:
        """This turn's prep rows (crew.take_prep consumes them), taken once per turn: a crew / pipeline turn that falls
        back to app mode keeps the referee's say + pushes (phase6-update-audit.md #3)."""
        if self._prep is None:
            self._prep = crew.take_prep(camp, turn, consume=False)
            self._fire["prep"] = turn   # dropped by the commit (a failed turn keeps them for the retry)
        return self._prep

    # ------------------------------------------------------------ Phase 2 in app mode (docs/features/phase2-app-mode.md)
    def _app_prep(self, camp, prompt: str) -> str:
        """A single-GM play turn: CODE FACTS + the events due + the hero-check shift (needs -> situation) + the time ask
        go into the turn's MEMORY block (not the system prompt: that one is cached). Starts the turn's time report."""
        facts, _ = self._code_prep(camp)
        self._p2, self._keep = {}, (needs.values(camp), needs._seen(needs._st(camp)))   # code-owned: the GM never moves them
        self._pre_tracks = referee.tracks(camp)   # phase5 gap 6: the referee judges what the GM's blocks write
        f = situation.facts(camp)
        # ponytail: a plan-free hero check (no skill / opponent / prep tag: the GM rolls, no plan exists), capability
        # 99 so the per-check never-rigged bound does not bite here (the GM is told to keep success possible instead)
        a = situation.assess(camp, {"actor": f["hero"], "capability": 99}, {}, f) or {"total": 0, "mods": [], "why": []}
        P2 = memory.APP["phase2"]
        rolls = ""
        if a["total"]:
            rolls = pipeline.fill(P2["rolls"], {"why": "; ".join(a["why"]), "cap": f"-{a['needs']}" if a["needs"] else "+0",
                                                "shift": f"{a['shift']:+d}"})
        play = [f"- {m['play']}" for m in a["mods"] if m["play"]]
        if play:
            rolls = "\n".join(x for x in (rolls, P2["play_head"], *play) if x)
        self._take_prep(camp, records.next_turn(camp, engine_native.state_map(camp))[0])   # referee
        extra = "\n\n".join(x for x in (referee.mask_unmet(camp, crew.prep_text(self._prep, self._due), self._last_scene),
                                        facts, rolls, self._menu(camp),
                                        P2["time_ask"]) if x)
        if memory.FOOT in prompt:
            i = prompt.index(memory.FOOT)
            return prompt[:i] + extra + "\n" + prompt[i:]
        return f"{memory.HEAD}\n{extra}\n{memory.FOOT}\n\n{prompt}"

    @staticmethod
    def _take_time(files: list[dict], got: dict) -> list[dict]:
        """The GM's STATE.md rows minutes / action_kind / practice go into `got` and out of the block (never saved);
        its world_date / absolute_day rows are dropped (the clock writes them at the commit). Other files untouched."""
        P2 = memory.APP["phase2"]
        keys, clock_rows = P2["time_rows"], P2["clock_rows"]
        out = []
        for f in files:
            if str(f.get("path", "")).replace("\\", "/").rsplit("/", 1)[-1] != "STATE.md" or f.get("section") \
                    or f.get("append"):
                out.append(f)
                continue
            if isinstance(f.get("rows"), str) and f["rows"] in keys + clock_rows:   # "@@ROW path field" + a bare value
                if f["rows"] in keys:
                    got[f["rows"]] = " ".join(str(f.get("content", "")).split())
                continue
            lines = []
            for ln in str(f.get("content", "")).splitlines(keepends=True):
                row = table_rows(ln)
                if row and row[0][0] in keys:
                    got[row[0][0]] = row[0][1]
                elif not (row and row[0][0] in clock_rows):
                    lines.append(ln)
            f = dict(f, content="".join(lines))
            if f.get("rows") is True and not table_rows(f["content"]):
                continue   # only time / clock rows: nothing left to save
            out.append(f)
        return out

    def _app_commit(self, camp, user_text: str):
        """After a single-GM play turn saved: the pipeline's commit (clock advance by the GM's minutes clamped to its
        action_kind, needs tick + effects, practice log, world_date / absolute_day, pass_out), then a stub fill when the
        hero stands in one. Yields the practice notes to show."""
        p, cal = self._p2, clock.calendar(camp)
        mins = clock.parse_duration(p["minutes"], cal) if p.get("minutes", "").strip() else None
        tags = [{"skill": s.strip()} for s in re.split(r"[,;]", p.get("practice", ""))
                if s.strip() and s.strip().lower() not in ("none", "-", "n/a")]
        plan = {"mode": "PLAY", "minutes": mins, "action_kind": p.get("action_kind", "").strip().lower() or "other",
                "practice": tags}
        # phase6-robustness.md: an idle-wave heart beat taken by a crew turn that fell back here keeps its changes
        heart = list(((self._prep or {}).get("heart") or {}).get("changes") or [])
        _rep, shown = self._commit2(camp, plan, user_text, heart + (p.get("changes") or []), {}, turn_file=False, keep=self._keep,
                                    seen=_seen_view(camp, self._pre_tracks, self._saved_paths))
        if shown:
            yield ("delta", "\n\n" + _shown_md(shown))
        n = records._turn_no(engine_native.state_map(camp))
        self._fill_world(camp, n, metrics.Turn())
        self._fill_phase3(camp, n, metrics.Turn())

    def _dice(self, plan: dict, camp, seed: int, cursor: int) -> tuple[list[dict], str]:
        """Roll targets, in order: the plan's modifier rulings (the formulas below read them) -> the dial (difficulty)
        -> hunger / fatigue (needs) -> the situation from the save (situation) -> the plan's skill acts (bonuses inside
        the gear cap) -> the 2d6 -> a skill_use re-roll of a check that went badly (drawn right after; the narrator and
        the Referee see the new result, self._ledger keeps both for the dice ledger). -> (outcomes, situation lines
        for the narrator / Scene Writer). A recall question (pipeline.is_recall) rolls nothing: the Director planned a
        memory check that failed and the scene made up wrong facts (paid GUI round 1)."""
        if pipeline.is_recall(self._move):
            if plan.get("checks"):
                self._m.event("recall", f"{len(plan['checks'])} check(s) dropped: the hero's own memory is not rolled")
            plan["checks"] = []
        if CMD_ROLLS and self._move.lstrip().startswith(CODE_NOTES):   # live 12-16: code rolled this command (/forage,
            plan["checks"] = []                                      # /travel, /haggle, a night roll): never twice
        skillfx.RULINGS.update({str(r["id"]): bool(r.get("applies")) for r in plan.get("rulings") or []
                                if isinstance(r, dict) and r.get("id")})
        # 12-25: "I kill Fat Bao. He is dead." went through with no dice -> code asks for the roll the plan left out
        foe = backstop.kill_target(self._move, self._present)
        if foe is not None and not any(situation.is_hero({"hero": practice.hero_id(camp)}, str(c.get("actor", ""))) for c in plan.get("checks") or []):
            plan["checks"] = [backstop.kill_check(self._move, foe, *power.fight_stat(camp))] + list(plan.get("checks") or [])
        difficulty.apply(plan, self._level)
        needs.apply(plan, camp, self._level)
        sit = situation.apply(plan, camp)
        pre, rr, notes = self._skill_acts(plan, camp)
        gear = self._loot_checks(plan, camp, pre)
        pinned = arena.pin(camp, plan) if store.is_save(camp) else []   # arena-races.md: the live foe's capability
        outs = pipeline.roll_checks(plan, seed, cursor)
        self._ledger = list(outs)
        for i in dict.fromkeys(rr):
            if 0 <= i < len(outs) and outs[i]["degree"] in referee.BAD_HERO:
                o = pipeline.roll_checks({"checks": [plan["checks"][i]]}, seed, cursor + pipeline.drawn(self._ledger))[0]
                self._ledger.append(o)
                notes.append(skillfx.sys_text("pre_reroll", {"action": outs[i]["action"], "was": outs[i]["degree"],
                                                             "now": o["degree"]}))
                outs[i] = o
        self._outs = outs
        return outs, "\n".join(x for x in (situation.director_lines(sit), gear, *pinned, *notes,
                                         referee.T["hidden_note"] if records.asks_secret(records.hidden_facts(camp), self._move) else "") if x)

    def _skill_acts(self, plan: dict, camp) -> tuple[dict, list[int], list[str]]:
        """phase5 gap 1: the plan's skill_acts, resolved BEFORE the roll. invoke -> its +1 on its check; skill_use ->
        adjudicated now: roll bonuses on its check, a reroll marks it for after the roll. Each accepted act becomes a
        commit request (`_pre`: the dice part is done) so its costs / uses / precedent / other ops are stored with the
        turn. No hero check at that index -> the first hero check; none at all -> the bonus waits (ROLL_MODS).
        -> ({check index: [{n, source}]}, re-roll indexes, notes for the narrator)."""
        pre, rr, notes = {}, [], []
        f = {"hero": practice.hero_id(camp)}
        hero = [k for k, c in enumerate(plan.get("checks") or []) if situation.is_hero(f, str(c.get("actor", "")))]
        for a in plan.get("skill_acts") or []:
            if not isinstance(a, dict):
                continue
            sk, i, why = str(a.get("skill") or ""), a.get("check", -1), str(a.get("reason") or "")
            i = i if i in hero else (hero[0] if hero else -1)
            bonus = []
            if a.get("op") == "invoke":
                req = {"op": "invoke", "skill": sk, "reason": why, "_pre": True}
                r = skillfx.invoke(camp, sk, why, {}, 0, 0, "")
                bonus = [] if "error" in r else [{"n": r["bonus"], "source": r["source"]}]
            else:
                try:
                    ch = json.loads(a.get("changes") or "[]")
                except ValueError:
                    ch = []
                req = {"op": "skill_use", "skill": sk, "situation": why, "changes": ch if isinstance(ch, list) else [],
                       "use": a.get("use", True) is not False, "_pre": True}
                r = skillfx.adjudicate(camp, sk, req["changes"], dict(skillfx.context(camp), situation=why, use=req["use"]))
                if "error" not in r:
                    name = r["note"].split(":", 1)[0]
                    bonus = [{"n": m["n"], "source": f"skill ({name})"} for m in r["roll_mods"] if m["kind"] == "bonus"]
                    rr += [i] if any(m["kind"] == "reroll" for m in r["roll_mods"]) else []
            if "error" in r:
                notes.append(pipeline.fill(P3["refused"], {"op": str(a.get("op", "")), "why": r["error"]}))
                continue
            if i < 0:
                ROLL_MODS.extend(bonus)
            else:
                pre.setdefault(i, []).extend(bonus)
            self._pre_reqs.append(req)
        P3_NOTES.extend(notes)
        return pre, rr, notes

    def _loot_checks(self, plan: dict, camp, pre: dict | None = None) -> str:
        """loot-classes-titles.md: each hero check gets loot.check_bonus (worn loot, sets, class rank, titles; capped)
        on its capability; a fight's checks count attack / defense too. The terms are kept for loot.wear at the
        commit. -> the Scene Writer line ('' = no bonus)."""
        f, fight = {"hero": practice.hero_id(camp)}, str(plan.get("action_kind") or "").lower() in ("fight", "fight_round")
        lines = []
        for k, c in enumerate(plan.get("checks", [])):
            if not situation.is_hero(f, str(c.get("actor", ""))):
                continue
            terms = situation.skill_terms(str(c.get("capability_from", ""))) + (["attack", "defense"] if fight else [])
            self._wear += terms
            sc, why = power.skill_success(camp, c)   # combinatorial-skills.md: a tagged skill's roles lift its check
            if why:
                c["capability"] = sc
                lines.append(why)
            b = loot.check_bonus(camp, terms)
            pet = housing.pet_perk(camp, terms)["bonus"]   # housing-mounts.md: the active pet, under the same cap
            # skillfx.md: waiting invoke / skill-use bonuses -> the first hero check; this plan's acts -> their check
            fx = ROLL_MODS[:] + (pre or {}).get(k, [])
            ROLL_MODS.clear()
            b["parts"] += [f"{m['source']} +{m['n']}" for m in fx]
            n = min(b["bonus"] + pet + sum(m["n"] for m in fx), loot.D["bonus_cap"])
            if n:
                lines.append(pipeline.fill(P3["bonus"], {"n": str(n), "action": str(c.get("action", "")),
                                                         "parts": ", ".join(b["parts"] + ([f"pet +{pet}"] if pet else []))}))
            if b["penalty"]:   # double-edged-items.md: drawbacks / after-costs / withdrawal, outside the cap
                lines.append(pipeline.fill(loot.D["notes"]["penalty_line"], {
                    "n": str(b["penalty"]), "action": str(c.get("action", "")), "parts": ", ".join(b["penalty_parts"])}))
            if n or b["penalty"]:
                c["capability"] = int(c.get("capability", 0)) + n - b["penalty"]
        return "\n".join(lines)

    def _commit2(self, camp, *a, **k) -> tuple[dict, list[str]]:
        """phase6-robustness.md: the whole commit (_commit2_in: Records + the after-steps ghost tick, ripple, referee
        prep) is ONE transaction: a failed write or a crash at any step leaves the previous turn, never a mix. In it:
        the turn's prep rows are dropped, its due events fired, its journal (the GM's own saves) closed. A cancelled
        turn never commits."""
        self._check()
        with camp.save.tx() if store.is_save(camp) else contextlib.nullcontext():
            f, self._fire = self._fire, {"timed": [], "event": [], "prep": None}
            if f["prep"] is not None:
                crew.drop_prep(camp, f["prep"])
            crew.fire_events(camp, f["event"])
            if store.is_save(camp):
                clock.fire(camp, f["timed"])
            rep = self._commit2_in(camp, *a, **k)
            if store.is_save(camp):
                camp.save.unstage()
            return rep

    def _commit2_in(self, camp, plan: dict, user_text: str, changes: list, ctx: dict, turn_file: bool = True,
                    keep=None, seen: list | None = None) -> tuple[dict, list[str]]:
        """Phase 2 at commit, ONE Records transaction: the plan's minutes (clamped to its action_kind; none outside
        PLAY / DIALOGUE and on a code command's note) advance the clock; hunger / fatigue tick over that span and
        their warned effects become ops; practice.guard drops AI requests that would edit the ledger or lower a
        practised skill (listed as rejected); practice.log adds the practice ops (auto-buy after the AI's DP ops);
        world_date + absolute_day come from the clock. keep = (needs values, needs_seen) to restore first (pipeline:
        BOOKKEEP rewrote STATE). seen = what a file-writing save (BOOKKEEP / app blocks) already wrote, as Referee-view
        ops (_seen_view): the referee judges them with the AI's requests; its cuts / refusals come back as corrective
        ops. Phase 5 gaps: the plan's pre-resolved skill acts join the requests first; `ruling` requests set this
        turn's modifier rulings before any formula runs; the skill audit + SKILLLOG rows after phase3_ops.
        -> (Records report, practice notes to show)."""
        SKILL_EVENTS.clear()
        rewards.EVENTS.clear()
        rul = [c for c in changes if isinstance(c, dict) and c.get("op") == "ruling"]
        skillfx.RULINGS.update({str(c.get("id")): c.get("applies") is True for c in rul if c.get("id")})
        changes, self._pre_reqs, seen = self._pre_reqs + [c for c in changes if c not in rul], [], seen or []
        changes = needs.money_items(changes, camp)
        code = user_text.lstrip().startswith(CODE_NOTES)
        ledger = ctx.pop("ledger", None) or []   # the turn's own rolls: into the dice ledger before any stir (draw order)
        scene_text = str(ctx.pop("scene", "") or "")   # the story shown this turn (B4b: narrated gear is checked)
        cmd_rolls, CMD_ROLLS[:] = list(CMD_ROLLS), []   # the command's rolls belong to its own narrated (code) turn only
        roll_lines = [l for l in (pipeline.dice_line(o) for o in cmd_rolls) if code and l not in scene_text]
        if roll_lines:   # paid GUI 12-18: name the code roll ("Rest roll:") so a chained night roll is not read as the move's
            roll_lines.insert(0, user_text.lstrip()[1:].split("]")[0].capitalize() + " roll:")
        # paid GUI round 1: a /forage find whose narrating (code) turn gave no item itself -> code adds the plain item
        finds, CMD_FINDS[:] = [f for f in CMD_FINDS if code and not any(_gives(c) for c in changes)], []
        kind = "none" if code or plan.get("mode", "PLAY") not in ("PLAY", "DIALOGUE") \
            else str(plan.get("action_kind") or "other")
        c0, stirs = loot.class_of(camp), []   # feedback-fx.md level_up: the class rank before this turn's practice
        n_turn = records.next_turn(camp, engine_native.state_map(camp))[0]
        RIPPLE_SUBJ.clear()
        with camp.save.tx() if store.is_save(camp) else contextlib.nullcontext():
            if keep is not None:
                needs._write(camp, *keep)
            t0 = clock.now(camp)
            used, _clamped = clock.advance(camp, plan.get("minutes") or None, kind)
            road = "" if code else self._road_floor(camp, changes, used)   # a code command's note: /travel already paid
            needs.tick(camp, t0, clock.now(camp))   # practice keeps `used` (the road's floor is no practice time)
            fx = needs.effects(camp, self._level, t0, clock.now(camp))
            gone = quests.expire(camp)["note"]   # deadlines passed by this turn's clock advance
            extra = []   # code-made requests (arena score): after the referee, routed by phase3_ops
            if store.is_save(camp):   # arena-races.md: a missed bout; this turn's exchanges scored (ops + hooks)
                gone = "\n".join(x for x in (gone, arena.tick(camp)["note"]) if x)
                sc = arena.score(camp, self._outs) if self._outs else {"error": ""}
                if "error" not in sc:
                    extra = sc["ops"] + list(sc["hooks"])
                    gone = "\n".join(x for x in (gone, sc["note"]) if x)
                    FX_EVENTS.extend({"event": "level_up", "archetype": "Arena", "rank": h["title"]}
                                     for h in sc["hooks"] if h.get("op") == "title")
            extra += [f["op"] for f in finds]   # forage.fallback's loot requests (-> loot.add)
            home = housing.settle(camp) if store.is_save(camp) else {}   # rent / wages / income since the last settle
            # referee.md must-fix 1: the referee sees ONLY the AI's requests; code's DP / movement come in as numbers
            # phase6-update-audit.md #1: a code command's note already logged its practice (/train, /haggle)
            tags = [] if code else practice.tags_from_plan(camp, plan, used)
            gain = sum(float(o.get("delta") or 0) for o in practice.log(camp, tags, prior=changes)["ops"]
                       if o.get("op") == "stat" and o.get("key") == "dp" and float(o.get("delta") or 0) > 0)
            fw = str(plan.get("firewall") or "ok")
            rf = referee.check(camp, {"turn": n_turn, "changes": list(changes) + seen, "rolls": self._outs,
                                      "intents": self._intents, "scene": self._last_scene, "player": user_text,
                                      "present": self._present, "code_gain": gain, "code_moved": bool(gone or self._due),
                                      "agency": [] if fw == "ok" else [plan.get("firewall_note") or fw]}, self._level)
            # quest / loot / class / title / reaction + wave 2 (dungeon / route / enter / clear / stir / animal / limit)
            # + skillfx (skill_effect / skill_upgrade / skill_use / skill_reset / invoke / modifier)
            ai, back = _seen_split(rf, seen)
            rejn = needs.guard(ai, camp)   # phase6-update-audit.md #4: hunger / fatigue are code-owned
            rejn += needs.funds_guard(ai, camp, self._outs)   # full-2: no negative money, no unpaid wares
            pay = 0
            if not code:   # 12-24: the player's word alone is no income
                over, pay = needs.gain_guard(ai, camp, self._outs,
                                              needs.stash(camp) if backstop.says_any(user_text, backstop.TAKE) else 0)
                rejn += over
                if over:   # the save may not remember money the purse never got
                    rejn += needs.money_lines(ai, camp)
                if over and not rf["say"]:
                    key, have = needs._coins(needs._st(camp))
                    rf["say"] = referee.say_purse((have or 0) + pay, key or quests._tmpl(camp)["coin"])
                over, name = needs.claim_guard(ai, camp, self._outs, user_text, self._scene0)
                rejn += over
                if name and not rf["say"]:
                    rf["say"] = referee.say_claim(name)
            if code:   # B4a: the code command already paid; the AI's coin op would charge the same purchase again
                rejn += needs.code_coin_guard(ai, camp)
            ai = [c for c in ai if _key(c) not in {r[0] for r in rejn}]
            if not code:
                needs.stash_move(ai, camp, user_text)
                over, name, won = needs.journal_guard(ai, camp, self._outs)   # the journal may not own what the bag lacks
                rejn += over
                ai = [c for c in ai if _key(c) not in {r[0] for r in over}] + won
                if name and not rf["say"]:
                    rf["say"] = referee.say_claim(name)
            if pay:
                ai.append({"op": "stat", "key": needs._coins(needs._st(camp))[0] or quests._tmpl(camp)["coin"], "delta": pay,
                           "new": True, "why": "the most one turn may pay (code)"})
            if not code:   # full-test: the AI narrates, code records (backstop.py: an untagged deed / study move)
                held = [r["item"] for r in learning.items(camp) if r["item"].lower() in learning._carried(camp)]
                ai += [o for o in (backstop.karma_op(plan, user_text, self._outs, ai),
                                   backstop.study_op(user_text, held, ai)) if o]
            # live 12-16: a study op with no duration counts the time this turn already passed (the move's 4 hours)
            ai = [dict(c, spent=int(used)) if isinstance(c, dict) and c.get("op") == "study" and not c.get("duration")
                  and used else c for c in ai]
            changes, rej3, notes = phase3_ops(camp, ai + back + extra, stirs, ctx.get("rng_cursor"), self._outs)
            found = [x["line"] for x in finds if _key(x["op"]) not in {r[0] for r in rej3}]   # shown only once added
            f = clock.state_fields(camp)
            au = referee.skill_audit(camp, SKILL_EVENTS, skillfx.NOTES, f["absolute_day"])   # skillfx.md must-fix 8
            skillfx.NOTES.clear()
            rw = rewards.audit(camp, changes, self._level)   # reward-proportionality.md: deeds vs their floors
            notes += rw["notes"]
            for a in (au, rw):
                if a["findings"]:
                    rf["findings"] += a["findings"]
                    rf["nudges"] += a["nudges"]
                    row = rf["ops"][-1]["values"]
                    row["catches"] = ",".join(sorted((set(row["catches"].split(",")) - {"-"})
                                                     | {x["kind"] for x in a["findings"]}))
            worn = loot.wear(camp, self._wear) if self._wear else {"ops": [], "note": ""}
            rej = practice.guard(changes, camp)
            bad = {r[0] for r in rej}
            # paid GUI round 1: open threads the shown scene names get this turn's last_touched (crew.touch_threads)
            changes = [c for c in changes if json.dumps(c, ensure_ascii=False, sort_keys=True) not in bad] + fx["ops"] \
                + crew.touch_threads(camp, scene_text or self._last_scene, changes) \
                + worn["ops"] + (home.get("ops") or []) + _resets(camp, t0) + _pending_fx() + au["ops"] + rw["ops"] \
                + ([{"op": "field", "file": "STATE.md", "key": "world_date", "value": f["world_date"], "why": road}]
                   if road else [])   # the travel-time floor's clock row (/why reads it back)
            pr = practice.log(camp, tags, prior=changes)
            rep = records.apply(camp, changes + pr["ops"] + rf["ops"][-1:],
                                dict(ctx, world_date_after=f["world_date"], absolute_day=f["absolute_day"],
                                     rejected=rej + rejn + rej3 + rf["rejected"]), turn_file=turn_file)
            if ledger:   # fair-dice-ledger.md: committed rolls
                diceledger.append(camp, diceledger.seed_of(camp), rep["turn"], ctx["rng_cursor"] - pipeline.drawn(ledger), ledger)
            if stirs:   # the AI's stirs were seeded rolls: into the dice ledger, STATE rng_cursor after the last one
                diceledger.append(camp, diceledger.seed_of(camp), rep["turn"], stirs[0][0], [o for _c, o, _e in stirs])
                self._patch_rng(camp, stirs[-1][2])
        P3_NOTES.extend(x for x in (*notes, worn["note"], gone, home.get("note"), road) if x)
        P3_NOTES.extend(pipeline.fill(P3["refused"], {"op": "party", "why": why})   # the AI may retry next turn
                        for req, why in rep["rejected"] if '"op": "party"' in req)
        joined = {str(c.get("npc") or "").lower() for c in rep.get("applied") or []
                  if isinstance(c, dict) and c.get("op") == "party" and c.get("act") == "join"}
        FX_EVENTS.extend({"event": "party_join", "name": d["name"]} for d in party.members(camp) if d["npc"] in joined)
        fx_rank(camp, c0)
        LADDER_ASK[0] = any(e["event"] == "ranked" for e in pr["events"])   # skill-ladder.md: evolve after a rank-up
        self._legacy(camp)
        rep["rejected"] = list(rep["rejected"]) + self._ghost_tick(camp)
        rep["rejected"] += self._ripple(camp, rep)
        if not rf["say"] and scene_text:   # B4b: the story has the hero wear a ware not owned -> corrected next turn
            ware = backstop.unowned_worn(referee.uncorrected(scene_text), trade.ware_names(camp),
                                         [it["item"] for it in charsheet.parse(camp)["items"]])
            if ware:
                rf["say"] = referee.say_unowned(ware)
        referee.commit(camp, rep["turn"] + 1, rf)   # nudges + the in-story correction -> the next turn's prep
        self.pass_out = fx["note"] if fx["pass_out"] else ""   # app.py runs the forced sleep as the next turn
        skillfx.RULINGS.clear()   # rulings hold for this turn only
        return rep, roll_lines + found + [e["text"] for e in pr["events"] if e["event"] != "practice"] \
            + ([rf["note"]] if rf["note"] else []) + ([road] if road else [])

    def _road_floor(self, camp, changes: list, used: int) -> str:
        """The travel-time floor (engine-fixes-2026-12-15.md): this turn's saved state moved the hero from the place the
        turn began in to another that known roads join (explore.road_minutes at the hero's /travel pace), in less game
        time than the road takes -> code adds the missing minutes to the clock. The move itself always stands; no road
        = nothing (portals, captures, story moves stay the GM's). -> the note to show / record ('' = nothing added).
        Call inside the commit, right after clock.advance. Twin: rust engine::road_floor."""
        pos = next((str(c.get("value") or "") for c in reversed([records.alias(c) for c in changes if isinstance(c, dict)])
                    if c.get("op") == "field" and str(c.get("key") or "").strip().lower() == "position"
                    and str(c.get("file") or "STATE.md").replace("\\", "/").rsplit("/", 1)[-1].lower() == "state.md"), None)
        a = self._at0
        b = explore._origin(camp, pos) if a and store.is_save(camp) else ""
        # paid GUI round 1: a /travel stopped halfway (road=) already paid half its road; only the rest is owed
        need = explore.road_minutes(camp, a, b, travel_speed(camp), self._road0) - used if b and b != a else 0
        if need <= 0:
            return ""
        clock.set_now(camp, clock.now(camp) + need)
        return explore.floor_note(camp, a, b, need + used, used)

    def _ripple(self, camp, rep: dict) -> list:
        """world-ripple.md must-fix 4 + 6, after ghost.tick: the turn's applied changes + this turn's skill-use subjects
        + the ghost beats that fired -> ripple.on_commit (code reactions applied now, AI reactions queued for the idle
        wave), then the news due now -> KNOWLEDGE rows. -> refused requests (log only)."""
        if not store.is_save(camp):
            return []
        try:
            return ripple_commit(camp, rep, [{"op": "skillfx", "subject": s} for s in RIPPLE_SUBJ]
                                 + [dict(f, op="ghost") for f in self._fired])
        except Exception as e:   # noqa: BLE001 - the turn is committed; a ripple failure never loses it
            return [["ripple", f"{type(e).__name__}: {e}"]]

    def _legacy(self, camp) -> None:
        """legacy-ironman.md after each commit: a New Game's first commit writes LEGACY.md (the Ironman choice, an
        NG+ seed keeps from_legend); then on_turn (ledger bump, an Ironman death seals the run) -> self.ended."""
        if not store.is_save(camp):
            return
        games = Path(self.cfg.games_dir)
        if self.ironman is not None and not legacy.info(camp).get("id"):
            legacy.start(camp, games, self.ironman)
            self.ironman = None
        self.ended = legacy.on_turn(camp, games)

    def _ghost_tick(self, camp) -> list:
        """ghost-hero.md after the commit + clock advance: an NG+ legend becomes a ghost (first commit), then the replay
        (due beats fire, broken ones diverge: the idle wave rewrites them). A beat the world saw grows the ghost's codex
        entry + its LEGENDS.md lines. -> the replay's refused requests (log only)."""
        self._fired = []
        if not store.is_save(camp):
            return []
        lid = legacy.info(camp).get("from_legend")
        if lid and not ghost.ghost(camp, ghost.D["id_prefix"] + lid):
            rec = next((x for x in legacy.hall(Path(self.cfg.games_dir)) if x.get("id") == lid), None)
            if rec:
                ghost.attach_legend(camp, rec)
        t = ghost.tick(camp)
        self._fired = t["fired"]   # ripple.on_commit logs them (ghost owns the beats: no double fire)
        for gid in {f["ghost"] for f in t["fired"]}:
            mem = ghost.remembered(camp, gid)
            for prop in mem["codex"]:
                codex.add(camp, prop)
            p = camp / ghost.D["legends_doc"]
            old = p.read_text(encoding="utf-8") if p.is_file() else ""
            head = f"## {gid}"
            if head in old and mem["legend_facts"]:   # code-written: the deeds the world saw, once each
                i = old.index(head)
                j = old.find("\n## ", i + len(head))
                j = len(old) if j < 0 else j
                sec = old[i:j].rstrip("\n")
                new = [x for x in mem["legend_facts"] if x not in sec]
                if new:
                    p.write_text(old[:i] + sec + "\n" + "\n".join(new) + "\n" + old[j:], encoding="utf-8")
        return t["rejected"]

    @staticmethod
    def _guard_files(camp, files: list[dict]) -> tuple[list[dict], list[str]]:
        """Pipeline BOOKKEEP writes files, not change requests: each entry for the campaign's PRACTICE.md / CHARACTER.md
        is checked by practice.guard as the matching request (write / append / section / field rows). -> (entries
        kept, ERROR lines for the refused ones: the one retry lists them)."""
        kept, errs = [], []
        for f in files or []:
            name = str(f.get("path", "")).replace("\\", "/").rsplit("/", 1)[-1]
            content = str(f.get("content", ""))
            if f.get("section"):
                reqs = [{"op": "section", "file": name, "heading": str(f["section"]), "text": content}]
            elif f.get("rows"):
                reqs = [{"op": "field", "file": name, "key": k, "value": v} for k, v in table_rows(content)] or \
                       [{"op": "field", "file": name, "key": str(f["rows"]), "value": " ".join(content.split())}]
            elif f.get("append"):
                reqs = [{"op": "append", "file": name, "text": content}]
            else:
                reqs = [{"op": "write", "file": name, "text": content}]
            why = [w for _r, w in practice.guard(reqs, camp) + p3_guard(reqs)]
            if why:
                errs.append(f"ERROR: {f.get('path', '')}: {why[0]}")
            else:
                kept.append(f)
        return kept, errs

    def _fill_world(self, camp, turn: int, side=None) -> None:
        """era-world.md: the hero stands in a stub of the world tree -> one call with world.fill_prompt, the reply is
        stored by world.fill_stub (the place is locked then); one retry with the refusals (eras.json fill_retry)."""
        if not store.is_save(camp):
            return
        try:
            pid = world.find(camp, world.here(engine_native.state_map(camp).get("position", "")))
            ask = world.fill_prompt(camp, pid) if pid else ""
        except Exception:   # noqa: BLE001 - no world tree: nothing to fill
            return
        if not ask:
            return
        msgs = [{"role": "system", "content": ask}, {"role": "user", "content": "Reply with the JSON object only."}]
        for _ in range(2):
            text = _drain(self._once(msgs, side=side))
            data = next((v for v in crew._objects(text) if isinstance(v, dict) and "place" in v), None)
            errs = world.fill_stub(camp, pid, data, turn) if data is not None else ['no JSON object with a "place"']
            if not errs:
                return
            msgs += [{"role": "assistant", "content": text or EMPTY},
                     {"role": "user", "content": pipeline.fill(world.D["fill_retry"], {"errors": "\n".join(errs)})}]

    def _fill_phase3(self, camp, turn: int, side=None, spent: int = 0) -> None:
        """phase3-wave1-integration.md, a model call only when needed: a merchant (trade/merchant) for the hero's
        settlement when it has a market and no merchant yet, and the quest giver (quests/propose) every giver_every
        turns while no quest is open and the hero stands in the world tree. One retry each with code's refusals.
        spent = wave-budget calls already taken this wave (skill-smith.md: the Smith on the small crew)."""
        if not store.is_save(camp):
            return
        self._fill_wave2(camp, turn, side)
        # lineage-integration.md: ONE budget per idle wave (crew size small 1 / medium 2 / full 4): ripple reactions,
        # then ghosts (extraction + lineage.schedule jobs), then community summaries with what is left
        left = self._fill_ripple(camp, side, max(0, WAVE_BUDGET.get(crew.size(self.cfg), 4) - spent))
        left = self._fill_ghost(camp, side, left)
        self._fill_summaries(camp, side, left)
        try:
            pid = world.find(camp, world.here(engine_native.state_map(camp).get("position", "")))
            market = bool(pid) and not trade.merchants_at(camp, pid) and \
                any(s == "market" for s, _t, _p in world.services_at(camp, pid))
            if market:
                t, r, T = trade._template(trade._db(camp)), world._row(world._save(camp), pid), trade.D
                ask = pipeline.fill(P3["merchant"], {
                    "place": r["name"] if r else pid, "place_id": pid, "era": t["key"], "coin": t["coin"],
                    "max_rank": str(T["max_rank"]), "tiers": ", ".join(trade.TIERS),
                    "classes": ", ".join(sorted(T["classes"])), "grades": ", ".join(trade.GRADES),
                    "max_stock": str(T["max_stock"])})
                self._ask_store(ask, lambda x: trade.add_merchant(
                    camp, next((v for v in crew._objects(x) if isinstance(v, dict)), None)), side)
            if pid and turn > 0 and turn % P3["giver_every"] == 0 and \
                    not any(q["state"] in quests.OPEN for q in quests.log(camp)):
                self._ask_store(quests.propose_prompt(camp) + "\n\n" + clock.code_facts(camp),
                                lambda x: self._offer_all(camp, x), side)
        except Exception:   # noqa: BLE001 - optional preparation: never break play
            return

    def _fill_ghost(self, camp, side=None, budget: int = 4) -> int:
        """ghost-hero.md + lineage-integration.md, inside the wave budget: a ghost with no beats yet -> the extraction
        pass (once, mark in game.db meta ghost_asked; a lineage ghost's beats then go into fact_beat via
        lineage.record_beats), then lineage.schedule(left) jobs (diverged beats -> the rewrite pass; aging +
        `queued` carry the rest to later waves). -> the budget left."""
        try:
            items = []
            have = [x for x in (camp.save.meta("ghost_asked") or "").split(",") if x]
            for g in ghost.ghosts(camp):
                gid = g["id"]
                if len(items) < budget and gid not in have and not ghost.beats(camp, gid):
                    have.append(gid)

                    def store_beats(ai, gid=gid):
                        r = ghost.load_beats(camp, gid, ai)
                        if r.get("stored"):
                            lineage.record_beats(camp, gid)   # 0 when not a lineage run / already kept
                        return r
                    items.append((ghost.extract_prompt(camp, gid),
                                  lambda x, f=store_beats: _ghost_keep(x, "beats", f, ("stored",))))
            if items:
                camp.save.set_meta("ghost_asked", ",".join(have))   # set BEFORE asking (never asked twice)
            for j in lineage.schedule(camp, budget - len(items))["jobs"]:
                gid = j["ghost"]
                items.append((ghost.rewrite_prompt(camp, gid), lambda x, gid=gid: _ghost_keep(
                    x, "rewrites", lambda ai: ghost.apply_rewrites(camp, gid, ai), ("rewritten", "dropped", "kept"))))
            self._ask_all(items, side)
            return max(0, budget - len(items))
        except Exception:   # noqa: BLE001 - optional preparation: never break play
            return 0

    def _fill_ripple(self, camp, side=None, budget: int = 4) -> int:
        """world-ripple.md must-fix 5: the queued AI reactions whose news reached their owner, inside the wave budget;
        no / bad reply closes the job (apply_reaction(None)); their next hop waits for the next wave. Ghosts are never
        asked here (ghost.tick + _fill_ghost own the beats). -> the budget left."""
        try:
            jobs = ripple.wave(camp, budget)

            def keep(text, job):
                ripple.apply_reaction(camp, job, next((v for v in crew._objects(text) if isinstance(v, dict)), None))
                return []   # closed either way: no retry
            self._ask_all([(ripple.prompt(j), lambda x, j=j: keep(x, j)) for j in jobs], side)
            return max(0, budget - len(jobs))
        except Exception:   # noqa: BLE001 - optional preparation: never break play
            return 0

    def _fill_summaries(self, camp, side=None, budget: int = 0) -> None:
        """world-lineage.md: the dirty community summaries (freshest first) with what the wave left; a bad answer leaves
        the cluster dirty for a later wave (after the one retry)."""
        try:
            def keep(text, job):
                r = summaries.apply(camp, job, next((v for v in crew._objects(text) if isinstance(v, dict)), None))
                return [] if r["stored"] or r["state"] == "gone" else ['no JSON object with "summary"']
            self._ask_all([(summaries.prompt(j), lambda x, j=j: keep(x, j)) for j in summaries.jobs(camp, budget)], side)
        except Exception:   # noqa: BLE001 - optional preparation: never break play
            return

    def _ask_all(self, items, side=None) -> None:
        """_ask_store for a whole idle wave: items = [(system prompt, keep(text) -> errors)]. The asks run
        CONCURRENTLY; keep (the store) runs ONE AT A TIME in item order (Records is the single writer); the ones with
        errors get their one retry together (world fill_retry)."""
        from concurrent.futures import ThreadPoolExecutor
        conv = [[{"role": "system", "content": a}, {"role": "user", "content": P3["json_only"]}] for a, _ in items]
        todo = list(range(len(items)))

        def ask(i):
            try:
                return _drain(self._once(conv[i], side=side))
            except Exception:   # noqa: BLE001 - a failed call = an empty reply (keep refuses it)
                return ""
        for _ in range(2):
            if not todo:
                return
            with ThreadPoolExecutor(max_workers=len(todo)) as pool:
                texts = list(pool.map(ask, todo))
            nxt = []
            for i, text in zip(todo, texts):
                errs = items[i][1](text)
                if errs:
                    conv[i] += [{"role": "assistant", "content": text or EMPTY},
                                {"role": "user", "content": pipeline.fill(world.D["fill_retry"], {"errors": "\n".join(errs)})}]
                    nxt.append(i)
            todo = nxt

    @staticmethod
    def _offer_all(camp, text: str) -> list[str]:
        """The quest giver's JSON array -> quests.offer each; the errors only when none was stored (a retry would
        offer the stored ones twice)."""
        return RPGEngine._add_all(text, lambda p: quests.offer(camp, p), "quest proposals")

    @staticmethod
    def _add_all(text: str, add, what: str) -> list[str]:
        """A JSON array reply (else every JSON object in it) -> add(item) each (-> {errors}); the errors only when none
        was stored (a retry would add the stored ones twice)."""
        i = text.find("[")
        try:
            got = json.JSONDecoder().raw_decode(text, i)[0] if i >= 0 else None
        except json.JSONDecodeError:
            got = None
        got = got if isinstance(got, list) else crew._objects(text)
        errs, stored = [], 0
        for p in got:
            v = add(p)
            errs += v["errors"]
            stored += not v["errors"]
        return [] if stored else errs or [f"no {what} in a JSON array"]

    def _fill_room(self, camp, side=None) -> None:
        """dungeons-travel.md: the hero stands in a stub room -> explore.room_prompt -> fill_room (locked after)."""
        try:
            rid = explore._pos(camp)["here"] if store.is_save(camp) else ""
            ask = explore.room_prompt(camp, rid) if rid.startswith("room:") else ""
            if ask:
                self._ask_store(ask, lambda x: explore.fill_room(
                    camp, rid, next((v for v in crew._objects(x) if isinstance(v, dict)), None))["errors"], side)
        except Exception:   # noqa: BLE001 - optional preparation: the AI describes an unfilled room freely
            return

    def _fill_wave2(self, camp, turn: int, side=None) -> None:
        """phase3-wave2-integration.md, model calls only when needed (after the commit / in the idle wave): the stub
        room the hero entered; the calendar keeper once per settlement reached (once anywhere while the almanac is
        empty); the cartographer once per place with no known road; the codex writer when hero knowledge no codex key
        covers is newer than the last ask. Asked marks live in game.db meta (almanac_asked, routes_asked,
        codex_asked_turn), set before asking so a failing reply never re-asks every turn."""
        self._fill_room(camp, side)
        try:   # dungeons-travel.md: a sighted dungeon (a `dungeon` op without floors) -> the architect's outline
            ask = explore.outline_ask(camp)
            if ask:
                self._ask_store(ask, lambda x: explore.keep_outline(camp, x), side)
        except Exception:   # noqa: BLE001 - optional preparation: never break play
            pass
        meta, save = camp.save.meta, camp.save

        def mark(key: str, item: str) -> bool:
            have = [x for x in (meta(key) or "").split(",") if x]
            if not item or item in have:
                return False
            save.set_meta(key, ",".join(have + [item]))
            return True

        try:
            pid = world.find(camp, world.here(engine_native.state_map(camp).get("position", "")))
            rows = world._chain_rows(world._save(camp), pid) if pid else []
            town = next((r["id"] for r in rows if r["level"] == "settlement"), "")
            if mark("almanac_asked", town or ("*" if pid and not almanac.events(camp) else "")):
                self._ask_store(almanac.propose_prompt(camp) + "\n\n" + clock.code_facts(camp),
                                lambda x: self._add_all(x, lambda p: almanac.add(camp, p), "almanac events"), side)
        except Exception:   # noqa: BLE001 - optional preparation: never break play
            pass
        try:
            at = explore._origin(camp)
            if at and not explore.routes(camp, at) and mark("routes_asked", at):
                self._ask_store(explore.routes_prompt(camp) + "\n\n" + clock.code_facts(camp),
                                lambda x: self._add_all(x, lambda p: explore.add_route(camp, p), "roads"), side)
        except Exception:   # noqa: BLE001
            pass
        try:
            since = int(meta("codex_asked_turn") or 0)
            if codex.unmatched(camp, since):
                save.set_meta("codex_asked_turn", str(turn))
                self._ask_store(codex.write_prompt(camp, since),
                                lambda x: self._add_all(x, lambda p: codex.add(camp, p), "codex entries"), side)
        except Exception:   # noqa: BLE001
            pass

    def home_ask(self, camp, cmd: str, arg: str, text: str = "") -> dict:
        """housing-mounts.md commands the AI invents first: /rent /buyhome (housing/property -> acquire), /hire and
        /home upgrade (housing/household -> hire / upgrade at the home here), /mount /pet (housing/animal ->
        add_animal, bought; an owned animal's name just brings it along, no ask). One JSON ask + one retry with code's
        refusal; the module call + its coins ops run as ONE transaction / COMMAND turn. -> {"note"} (the next turn's
        player text, "[home] ...") or {"error"}. Call off the UI thread (a model call)."""
        words = arg.split()
        if cmd == "/home":
            if not words or words[0].lower() != "upgrade" or len(words) < 2:
                return {"error": USAGE[cmd]}
            arg = " ".join(words[1:])
        elif not words:
            return {"error": USAGE[cmd]}
        H, save = housing.D, housing._db(camp)
        t = housing._template(save)
        fill = lambda pid, v: pipeline.fill(prompts.get(pid), {k: str(x) for k, x in v.items()})   # noqa: E731
        if cmd in ("/mount", "/pet"):
            a = next((x for x in housing._animals(save) if x["name"].lower() == arg.lower()), None)
            if a:
                return code_command(camp, "/stable", a["id"], text)
            ask = fill("housing/animal", {"what": f"a {cmd[1:]} the player buys: {arg}", "era": t["key"],
                                          "mount_classes": ", ".join(H["mounts"]), "pet_classes": ", ".join(H["pets"])})
            run = lambda d: housing.add_animal(camp, d, buy=True)   # noqa: E731
        elif cmd in ("/rent", "/buyhome"):
            pid = world.find(camp, world.here(needs._st(camp).get("position", "")))
            if not pid:
                return {"error": H["err_no_world"]}
            tenure = "rent" if cmd == "/rent" else "own"
            ask = fill("housing/property", {
                "place": (world._row(save, pid) or {}).get("name", pid), "place_id": pid, "era": t["key"],
                "coin": t["coin"], "kinds": ", ".join(k for k, v in H["kinds"].items()
                                                      if (v["rent"] if tenure == "rent" else v["buy"] or k == "land")),
                "uses": ", ".join(H["uses"]), "max_acres": H["max_acres"]}) + "\n" + \
                pipeline.fill(P3["home_wish"], {"tenure": tenure, "what": arg})
            run = lambda d: housing.acquire(camp, dict(d, tenure=tenure))   # noqa: E731
        else:   # /hire, /home upgrade
            hid = housing.home_here(camp)
            if not hid:
                return {"error": P3["no_home"]}
            ask = fill("housing/household", {
                "home": housing._holding(save, hid)["name"], "home_id": hid,
                "what": ("staff: " if cmd == "/hire" else "an upgrade: ") + arg, "tiers": ", ".join(H["wages"]),
                "upgrade_kinds": ", ".join(H["upgrades"])})
            run = (lambda d: housing.hire(camp, hid, d)) if cmd == "/hire" else (lambda d: housing.upgrade(camp, hid, d))
        out: dict = {}

        def keep(x: str) -> list[str]:
            d = next((v for v in crew._objects(x) if isinstance(v, dict)), None)
            if d is None:
                return ["no JSON object"]
            try:
                with camp.save.tx():
                    lim = housing.set_limit(camp, d["limit"]) if isinstance(d.get("limit"), dict) else {}
                    r = run({k: v for k, v in d.items() if k != "limit"})
                    if "error" in r:
                        raise ValueError(r["error"])
                    _apply_cmd(camp, r.get("ops") or [], cmd, text or f"{cmd} {arg}".strip())
            except ValueError as e:
                out["error"] = str(e)
                return [str(e)]
            out.clear()
            out["note"] = "[home] " + r["note"] + ("\n" + lim["note"] if lim.get("note") else "")
            return []

        self._ask_store(ask, keep)
        return out or {"error": "no reply"}

    def game_ask(self, camp, cmd: str, arg: str, text: str = "") -> dict:
        """phase3-wave3-integration.md: the game commands that need ONE AI ask first (+ one retry with code's
        refusal), then code runs the game as a COMMAND turn: /play (games/casino-table -> tavern_games.start), /fish
        (games/cookfish-species when the water has no species yet), /contest (cookfish-contest SETUP), /arena seek
        (arena-foe -> add_foe), /race enter|watch (arena-race -> card), /move (the hero's move, then the NPC's pick
        from games/board-move -> npc_play; no provider / a bad reply = code's bot). Other /arena /race words are
        code only. -> {note[, card, done]} / {error}. Call off the UI thread."""
        sealed = legacy.writable(camp)
        if sealed:
            return {"error": sealed}
        if cmd == "/ghost":
            return self.ghost_import(camp, arg)
        if cmd == "/lineage":
            return self.lineage_cmd(camp, arg)
        words, text = arg.split(), text or f"{cmd} {arg}".strip()
        if cmd in ("/arena", "/race") and not (words and words[0].lower() in ("seek", "enter", "watch")):
            return code_command(camp, cmd, arg, text)
        out: dict = {}
        here = world.find(camp, world.here(needs._st(camp).get("position", "")))
        place = (world._row(world._save(camp), here) or {}).get("name", "here") if here else "here"
        era = trade._template(trade._db(camp))["key"] if store.is_save(camp) else ""

        def run(fn):   # keep(): one JSON reply -> the module call inside ONE tx; an error rolls back + is retried
            def keep(x: str) -> list[str]:
                i = min([j for j in (x.find("["), x.find("{")) if j >= 0] or [-1])
                try:
                    d = json.JSONDecoder().raw_decode(x, i)[0] if i >= 0 else None
                except json.JSONDecodeError:
                    d = None
                try:
                    with camp.save.tx():
                        r = fn(d)
                        if "error" in r:
                            raise ValueError(r["error"])
                except ValueError as e:
                    out["error"] = str(e)
                    return [str(e)]
                out.clear()
                out.update(r)
                return []
            return keep

        if cmd == "/play":
            if len(words) < 2 or words[0] not in tavern_games.D["games"] or not words[1].isdigit():
                return {"error": USAGE[cmd]}
            game, bet = words[0], int(words[1])

            def sit(d):
                d = d if isinstance(d, dict) else {}
                r = tavern_games.start(camp, game, bet, d.get("title", ""), d.get("opponent", ""), d.get("nerve", ""))
                if "error" not in r:
                    _settle_game(camp, cmd, r, text)
                    r["note"] = "[games] " + (r["note"] or f"{r['state']['title']}: {r['view']}")
                return r
            self._ask_store(pipeline.fill(prompts.get("games/casino-table"), {
                "game": game, "rules": tavern_games.rules(game), "place": place, "era": era,
                "title_max": str(tavern_games.D["title_max"]), "opponent": "", "title": ""}), run(sit))
        elif cmd == "/fish":
            res = cookfish.fish(camp, arg or None)
            if res.get("need_species"):
                pid, w = res["need_species"], res["water"]
                self._ask_store(pipeline.fill(prompts.get("games/cookfish-species"), {
                    "water": w, "place": place, "era": era, "rarities": ", ".join(cookfish.RAR)}),
                    run(lambda d: (lambda e: {"error": "; ".join(e)} if e else {"ok": 1})(cookfish.add_species(camp, pid, d))))
                if "error" in out:
                    return out
                res = cookfish.fish(camp, arg or None)
            if "error" in res:
                return {"error": res["error"]}
            with camp.save.tx():
                _settle_game(camp, cmd, res, text, res["minutes"], "wait")
            if res.get("catch") and res["catch"]["rarity"] != cookfish.RAR[0]:
                FX_EVENTS.append({"event": "item_get", "name": res["catch"]["item"], "rarity": res["catch"]["rarity"]})
            _voice("games/cookfish-voice", {})
            return {"note": "[games] " + res["note"], "card": res["note"]}
        elif cmd == "/contest":
            if not arg:
                return {"error": USAGE[cmd]}

            def enter(d):
                d = d if isinstance(d, dict) else {}
                r = cookfish.contest(camp, arg, d.get("rivals"), d.get("prize"))
                if "error" not in r:
                    _settle_game(camp, cmd, r, text, r["minutes"], "craft")
                    r["note"], r["card"] = "[games] " + r["note"], r["note"]
                    if r["won"] and r["prize"]["item"]:
                        FX_EVENTS.append({"event": "item_get", "name": r["prize"]["item"], "rarity": "rare"})
                return r
            self._ask_store(pipeline.fill(prompts.get("games/cookfish-contest"), {
                "place": place, "max_rivals": str(cookfish.D["max_rivals"]), "max_rank": str(cookfish.D["max_rank"])}),
                run(enter))
            if out.get("card"):
                _voice("games/cookfish-contest", {"place": place, "max_rivals": cookfish.D["max_rivals"],
                                                  "max_rank": cookfish.D["max_rank"]})
        elif cmd == "/arena":   # seek: a new foe
            def foe(d):
                r = arena.add_foe(camp, d)
                return r if "error" in r else {"note": "[games] " + r["note"] + " (/arena book " + r["id"] + ")"}
            self._ask_store(pipeline.fill(prompts.get("games/arena-foe"), {
                "place": place, "rank": arena.ladder(camp).get("rank_name", "")}), run(foe))
        elif cmd == "/race":   # enter | watch [foot|mount]
            kind = words[1].lower() if len(words) > 1 and words[1].lower() in arena.D["skills"]["race"] else "foot"
            enter_ = words[0].lower() == "enter"
            speed = housing.travel_mod(camp)
            mods = needs.roll_penalty(camp) if hasattr(needs, "roll_penalty") else 0

            def card(d):
                r = arena.card(camp, d, enter_, 0 if speed.get("blocked") else speed["speed_pct"], mods)
                if "error" not in r:
                    _settle_game(camp, cmd, r, text)
                    r["note"], r["card"] = "[games] " + r["note"] + " (/bet <runner> <stake>, /race run)", r["note"]
                return r
            self._ask_store(pipeline.fill(prompts.get("games/arena-race"), {"kind": kind, "place": place, "era": era}),
                            run(card))
        else:   # /move
            g = board_get(camp)
            if not g:
                return {"error": "No board game is open: /chess or /checkers <npc> [stake]."}
            if not arg:
                return {"error": USAGE[cmd]}
            r = boardgames.play(g, arg)
            if "error" in r:
                return {"error": r["error"]}
            g, notes = r["game"], [r["note"]]
            if not boardgames.status(g)["over"]:   # the NPC's reply: the AI picks from code's legal list
                ml = boardgames.move_list(g)
                ask = pipeline.fill(prompts.get("games/board-move"), {
                    "npc": g["npc"] or "the opponent", "game": g["game"],
                    "side": boardgames.D["sides"]["wb".replace(g["hero"], "")], "persona": g["npc"] or "a local player",
                    "skill": practice.rank_name(min(5, g["level"] * 2)), "legend":
                        "upper case = White, lower case = Black, . = empty",
                    "board": boardgames.board_text(g), "last": r.get("san") or r["move"],
                    "moves": "\n".join(f"{m}  {s}" for m, s in ml)})
                try:
                    reply = _drain(self._once([{"role": "system", "content": ask},
                                               {"role": "user", "content": "Your move."}]))
                except Exception:   # noqa: BLE001 - no provider / a failed call: code's bot plays
                    reply = ""
                n = boardgames.npc_play(g, reply, diceledger.seed_of(camp) + len(g["moves"]))
                if "error" not in n:
                    g = n["game"]
                    notes.append(n["note"] + ("" if n["fallback"] else "  " + " ".join(reply.split("\n", 1)[1:])[:200]))
            with camp.save.tx():
                note = _board_done(camp, g, {"note": "\n".join(notes)}, text)
            return {"note": "[games] " + note, "done": boardgames.status(g)["over"]}
        return out or {"error": "no reply"}

    def _pack_arg(self, name: str) -> Path:
        """A pack argument: a path, else games/packs/<name>[.lbworld]."""
        packs, name = Path(self.cfg.games_dir) / "packs", name.strip().strip('"')
        p = Path(name)
        return p if p.is_file() else next((x for x in (packs / name, packs / (name + ".lbworld")) if x.is_file()), p)

    def lineage_cmd(self, camp, arg: str) -> dict:
        """lineage-integration.md: /lineage import <pack> (branch_import: their differences become ripple news, nothing
        overwritten) | /lineage letter <n> (the n-th what-if, one AI ask -> {letter}). -> {card} / {error}."""
        w = arg.split(maxsplit=1)
        verb = w[0].lower() if w else ""
        if verb == "import" and len(w) == 2:
            r = lineage.branch_import(camp, self._pack_arg(w[1]))
            if "error" in r:
                return r
            news = ripple.due_news(camp)
            rej = r["ripple"]["rejected"] + (records.apply(camp, news, {}, turn_file=False)["rejected"] if news else [])
            return {"card": f"Another branch of this world meets yours (common past: {r['ancestor'] or 'none'}). "
                            f"{len(r['events'])} differences travel as news; owners will react. /lineage shows the "
                            f"branch." + (f" ({len(rej)} news items refused by the save's rules.)" if rej else "")}
        if verb == "letter" and len(w) == 2 and w[1].strip().isdigit():
            rows = lineage.whatifs(lineage.tables(camp))
            n = int(w[1])
            if not 1 <= n <= len(rows):
                return {"error": f"no what-if {n} (there are {len(rows)})"}
            box = {}

            def keep(text):
                ai = next((v for v in crew._objects(text) if isinstance(v, dict) and v.get("letter")), None)
                if ai is None:
                    return ['no JSON object with "letter"']
                box["letter"] = ghost._txt(ai["letter"], 1200)
                return []
            self._ask_store(lineage.whatif_prompt(rows[n - 1]), keep)
            return {"card": box["letter"]} if box else {"error": "no reply"}
        return {"error": USAGE["/lineage"]}

    def ghost_import(self, camp, arg: str) -> dict:
        """ghost-hero.md: /ghost import <pack> (a path, or a name in games/packs) -> ghost.import_pack -> the extraction
        pass now (one retry). -> {card} / {error}. Call off the UI thread."""
        w = arg.split(maxsplit=1)
        if len(w) < 2 or w[0].lower() != "import":
            have = ", ".join(p.name for p in worldpack.list_packs(Path(self.cfg.games_dir))) or "none"
            return {"error": f"{USAGE['/ghost']}\npacks in games/packs: {have}"}
        r = ghost.import_pack(camp, self._pack_arg(w[1]))
        if "error" in r:
            return r
        self._fill_ghost(camp)
        g = ghost.ghost(camp, r["ghost"]) or {"name": r["ghost"]}
        return {"card": f"{g['name']} now walks this world ({len(ghost.beats(camp, r['ghost']))} steps of their old "
                        f"path). /ghost shows what you learn of them."}

    def _ask_store(self, ask: str, keep, side=None) -> None:
        """One JSON ask (system = `ask`) -> keep(reply text) -> errors; one retry listing them (world fill_retry)."""
        msgs = [{"role": "system", "content": ask}, {"role": "user", "content": P3["json_only"]}]
        for _ in range(2):
            text = _drain(self._once(msgs, side=side))
            errs = keep(text)
            if not errs:
                return
            msgs += [{"role": "assistant", "content": text or EMPTY},
                     {"role": "user", "content": pipeline.fill(world.D["fill_retry"], {"errors": "\n".join(errs)})}]

    @staticmethod
    def _patch_rng(camp: Path, cursor: int) -> None:
        p = camp / "STATE.md"
        try:
            if p.is_file():
                p.write_text(patch_cursor(p.read_text(encoding="utf-8", errors="replace"), cursor), encoding="utf-8")
        except OSError:
            pass   # the next turn reads the model's own row (or 0): never a crash

    @staticmethod
    def _usage_anthropic(mt, final) -> None:
        """Anthropic final message usage -> metrics (cache writes + reads count as input)."""
        u = getattr(final, "usage", None)
        n = lambda k: v if isinstance(v := getattr(u, k, None), int) else 0   # noqa: E731
        if u is not None:
            mt.usage(n("input_tokens") + n("cache_creation_input_tokens") + n("cache_read_input_tokens"),
                     getattr(u, "output_tokens", None) if isinstance(getattr(u, "output_tokens", None), int) else None,
                     n("cache_read_input_tokens"))

    @staticmethod
    def _usage_openai(mt, chunk) -> None:
        """The include_usage chunk of an OpenAI-compatible stream -> metrics."""
        u = getattr(chunk, "usage", None)
        if u is not None and isinstance(getattr(u, "prompt_tokens", None), int):
            c = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", None)   # the automatic prefix cache
            mt.usage(u.prompt_tokens, getattr(u, "completion_tokens", None), c if isinstance(c, int) else None)

    def _oai_stream(self, side=None, **kw):
        """chat.completions stream asking for usage (stream_options); a server that rejects stream_options is asked
        again without it, and not asked again this session. Opened through _opened (retry rule, esc closes it)."""
        if self._usage_ok:
            try:
                return self._opened(lambda: self.client.chat.completions.create(
                    stream=True, stream_options={"include_usage": True}, **kw), side)
            except Exception as e:
                if "stream_options" not in str(e):
                    raise
                self._usage_ok = False
        return self._opened(lambda: self.client.chat.completions.create(stream=True, **kw), side)

    def _record(self, user: str, assistant: str) -> None:
        """One player turn into self.messages in this provider's shape (openai: the system message seeds first).
        Never an empty assistant message (providers reject it): STUCK stands in."""
        if self.cfg.provider == "openai" and not self.messages:
            self.messages.append({"role": "system", "content": self.system})
        wrap = (lambda t: [{"text": t}]) if self._use_converse else (lambda t: t)
        assistant = assistant if assistant.strip() else STUCK
        self.messages += [{"role": "user", "content": wrap(user)}, {"role": "assistant", "content": wrap(assistant)}]

    def _once(self, msgs: list[dict], schema=False, side=None):
        """_once_raw with the cancel check (phase6-robustness.md): Esc stops a turn's hidden call (Director, cast,
        BOOKKEEP, repairs) at its next streamed piece. The idle wave (side) is not the turn: never cancelled."""
        if side is None:
            self._check()
        gen = self._once_raw(msgs, schema, side)
        while True:
            try:
                ev = next(gen)
            except StopIteration as e:
                return e.value
            if side is None:
                self._check()
            yield ev

    def _once_raw(self, msgs: list[dict], schema=False, side=None):
        """One tool-less streamed call on the player's provider: [system, user, (assistant, user)...] -> yields
        ("delta", text), returns the whole text; self._cut = it stopped at the token limit. schema=True asks for the
        plan schema where the server supports structured output (Ollama `format`, OpenAI `response_format`); a server
        that rejects it (400/422 naming the format) is asked again without, and not asked again this session.
        schema may also be (name, json_schema): another structured reply (the crew's cast agents).
        side: a metrics.Turn for a background call (the crew's idle wave): it gets the prompt metrics, and the call
        never touches self._cut or this turn's metrics (a turn may be running beside it)."""
        sname, sdef = (schema if isinstance(schema, tuple) else ("turn_plan", None))
        if self._lp and self._pre:   # low-end-phase-AB.md: every role behind the same shared prefix
            msgs = lowend.shape(msgs, self._pre)
        # content-guard.md: the rating line ends every system prompt (constant per campaign: the prefix stays cached)
        sysm = cguard.rated(msgs[0]["content"], self._rate) + (("\n\n" + self._hint) if self._hint else "")   # + the rewrite hint
        msgs = [dict(msgs[0], content=sysm)] + list(msgs[1:])
        full = msgs  # with the schema text: a server that refuses structured output is asked again with this
        if schema and ((self.cfg.provider == "openai" and self._schema_ok) or (self._use_converse and self._tool_ok)):
            msgs = pipeline.schema_once(msgs, sdef or pipeline.SCHEMA)   # token-cuts.md cut 6: the schema rides once
        system, rest = msgs[0]["content"], msgs[1:]
        model = (str(getattr(self.cfg, "json_model", "") or "").strip() if schema else "") or self.cfg.model   # cut 11
        mt = side or self._m
        mt.prompt(system, rest)
        text = ""
        if side is None:
            self._cut = False
        if self.cfg.provider == "openai":
            oll = ollama.detect(self.cfg)
            if oll:
                cap = None
                if self._lp and schema:   # a local profile caps structured replies (the single call: its own cap)
                    cap = self._lp["single_predict" if sname == "single" else "json_predict"]
                req = ollama.body(self.cfg, msgs, [], cap,
                                  "single" if sname == "single" else "json" if schema else "prose")
                req.pop("tools")
                mt.ctx = req["options"]["num_ctx"]
                if schema and self._schema_ok:
                    req["format"] = pipeline.schema_for("ollama", sdef, sname)
                for kind, v in ollama.chat(oll, req, self.cfg.openai_api_key, self._live if side is None else None):
                    if kind == "delta":
                        text += v
                        yield ("delta", v)
                    elif kind == "discard":   # an orphan </think>: everything so far was reasoning
                        text = ""
                        yield ("discard", "")
                    elif kind == "done":
                        if side is None:
                            self._cut = v.get("done_reason") in TRUNCATED
                        if v.get("prompt_eval_count"):
                            mt.prompt_tokens = max(mt.prompt_tokens or 0, v["prompt_eval_count"])
                        mt.usage(v.get("prompt_eval_count"), v.get("eval_count"))
                        self._timings(mt, oll, v)
                return text
            kw = {"response_format": pipeline.schema_for("openai", sdef, sname)} if schema and self._schema_ok else {}
            try:
                stream = self._oai_stream(model=model, messages=msgs, max_tokens=self.cfg.max_tokens, side=side, **kw)
            except Exception as e:
                if not (kw and schema_rejected(getattr(e, "status_code", None), str(e))):
                    raise
                self._schema_ok = False   # this server has no json_schema response_format: parse + repair instead
                stream = self._oai_stream(model=model, messages=full, max_tokens=self.cfg.max_tokens, side=side)
            for chunk in stream:
                self._usage_openai(mt, chunk)
                if not chunk.choices:
                    continue
                c = chunk.choices[0]
                if getattr(c, "finish_reason", None) and side is None:
                    self._cut = c.finish_reason in TRUNCATED
                if c.delta.content:
                    text += c.delta.content
                    yield ("delta", c.delta.content)
            return text
        if self._use_converse:
            kw = {}
            if schema and self._tool_ok:
                # Bedrock has no response_format: one forced tool whose input is the schema is its structured output
                kw["toolConfig"] = {"tools": [{"toolSpec": {"name": sname, "description": "Reply with the result.",
                                                            "inputSchema": {"json": sdef or pipeline.SCHEMA}}}],
                                    "toolChoice": {"tool": {"name": sname}}}
            # token-cuts.md cut 1: a cache checkpoint after the (stable) system on the models Bedrock caches for
            # (Claude, Nova); other models (Qwen, ...) have no explicit prompt caching on Converse: nothing is sent
            cp = [{"cachePoint": {"type": "default"}}] if converse_caches(model) else []
            call = dict(modelId=model, system=[{"text": system}] + cp,
                        messages=[{"role": x["role"], "content": [{"text": x["content"]}]} for x in rest],
                        inferenceConfig={"maxTokens": self.cfg.max_tokens})
            try:
                resp = self._opened(lambda: self.client.converse_stream(**call, **kw), side)
            except Exception as e:
                if not kw or "toolChoice" not in str(e) and "tool" not in str(e).lower():
                    raise
                self._tool_ok = False   # this model takes no forced tool: parse + lenient repair instead (session)
                call.update(system=[{"text": full[0]["content"]}] + cp,
                            messages=[{"role": x["role"], "content": [{"text": x["content"]}]} for x in full[1:]])
                resp = self._opened(lambda: self.client.converse_stream(**call), side)
            for ev in resp["stream"]:
                d = ev.get("contentBlockDelta", {}).get("delta", {})
                t = d.get("text") or (d.get("toolUse") or {}).get("input")
                if t:
                    text += t
                    yield ("delta", t)
                elif "messageStop" in ev and side is None:
                    self._cut = ev["messageStop"].get("stopReason") in TRUNCATED
                elif "metadata" in ev:
                    u = ev["metadata"].get("usage") or {}   # inputTokens excludes the cache reads / writes
                    n = [u.get(k) for k in ("inputTokens", "cacheReadInputTokens", "cacheWriteInputTokens")]
                    mt.usage(sum(x for x in n if isinstance(x, int)) if isinstance(n[0], int) else None,
                             u.get("outputTokens"), n[1] if isinstance(n[1], int) else None)
            return text
        with self._streaming(lambda: self.client.messages.stream(
                model=model, max_tokens=self.cfg.max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}], messages=rest),
                side) as stream:
            for chunk in stream.text_stream:
                text += chunk
                yield ("delta", chunk)
            final = stream.get_final_message()
            if side is None:
                self._cut = getattr(final, "stop_reason", None) in TRUNCATED
            self._usage_anthropic(mt, final)
        return text

    def _timings(self, mt, root: str, done: dict) -> None:
        """Phase A: one native Ollama call's timings -> metrics calls[]; /api/ps once per turn (gpu)."""
        mt.call(done)
        if getattr(mt, "_ps", False) or not ollama.want_ps(self.cfg):
            return
        mt._ps = True
        mt.gpu = ollama.ps(root, self.cfg.model)

    def _save(self, files: list[dict], dropped: list[dict] = ()) -> tuple[list[str], list[str]]:
        """Block entries through Sandbox.save (play turns: scoped to the campaign) -> (paths saved, ERROR lines).
        Entries an unclosed block dropped count as errors (the retry nudge asks for them again)."""
        out = self.sandbox.save(files, self._scope).splitlines() if files else []
        ok = [f["path"] for f, r in zip(files, out) if not r.startswith("ERROR")]
        self._m.block_files += len(ok)
        self._saved_paths += ok
        return ok, [r for r in out if r.startswith("ERROR")] + [
            memory.APP["cut"].replace("{path}", d["path"]) for d in dropped]

    def _save_blocks(self, flt: SaveFilter) -> list[str]:
        """Write every finished @@SAVE block (same path checks, writes counter, campaign) -> its ERROR lines."""
        errs: list[str] = []
        for b, cut in zip(flt.blocks, flt.cuts):
            b, ch = take_changes(b)   # Phase 3 requests (the block's trailing @@CHANGES list): the commit runs them
            if ch and self._p2 is not None:
                self._p2["changes"] = ch
            got, dropped = parse_block(b, cut)
            if self._p2 is not None:   # a single-GM play turn (phase2-app-mode.md): code owns time, date, practice
                got, refused = self._guard_files(self._scope, self._take_time(got, self._p2))
                errs += refused
            errs += self._save(got, dropped)[1]
        flt.blocks.clear()
        flt.cuts.clear()
        return errs

    def _app_system(self, phase: str) -> str:
        """The classic prompt with its SPEED + tools paragraphs swapped for the shared app wrapper, and the phase's
        rules (setup | resume + s0..s9, reduced map on custom endpoints) right after the core rules."""
        c, a = self._classic, memory.APP
        i, j = c.index("SPEED —"), c.index("=== core rules ===")
        k = c.index("=== end core rules ===") + len("=== end core rules ===")
        parts = ["setup"] if phase == "setup" else ["resume"] + [f"s{n}" for n in range(10)]
        # no topic tool: the rule files the pointers name are inlined instead — not on reduced (custom / local)
        # endpoints, whose small contexts are why they get the reduced map (+38-40K chars would undo it)
        refs = "" if self.reduced else self.sandbox.ref_text(a["inline"][phase], ["begin"] + parts)
        rules = "\n\n".join(t for t in [*(self.sandbox.stage_text(p) for p in parts), refs] if t)
        wrap = a["wrapper"] + ("\n\n" + a["setup"] if phase == "setup" else "")
        dial = "\n\n" + self._dial if phase == "play" and self._dial else ""
        return cut_pointers(c[:i] + wrap + "\n\n" + c[j:k] + "\n\n" + a["rules_open"] + "\n" + rules + "\n"
                            + a["rules_close"] + c[k:]) + dial

    def _set_phase(self, phase: str) -> None:
        """setup -> play once per campaign: rebuild the system prompt (openai: replace messages[0])."""
        if phase == self._phase:
            return
        self._phase, self.system = phase, self._app_system(phase)
        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0] = {"role": "system", "content": self.system}

    def _fmt(self) -> str:
        return "openai" if self.cfg.provider == "openai" else "converse" if self._use_converse else "anthropic"

    def _turn(self, user_text: str):
        if self.cfg.provider == "openai":
            return self._send_openai(user_text)
        if self._use_converse:
            return self._send_bedrock_converse(user_text)
        return self._send_anthropic(user_text)

    @staticmethod
    def _after_message(text: str, had_tools: bool) -> Iterator[tuple[str, str]]:
        """A message that ends in tool calls: keep its prose only if it's a real scene.
        ponytail: length heuristic (SCENE_MIN chars) — short pre-tool notes ("let me check
        the save…") are dropped; a scene narrated *before* the save calls is kept."""
        if had_tools:
            if len(text.strip()) < SCENE_MIN:
                yield ("discard", "")
            yield ("status", PREPARING)

    def _stuck(self, msg: dict, show: bool = True) -> Iterator[tuple[str, str]]:
        """Looping (or MAX_ROUNDS hit, or an empty reply): close the turn with a short line (keeps user/assistant
        alternation and never an empty assistant message; the commit nudge still runs if nothing was saved).
        show=False: an empty reply after tool rounds (the scene came earlier) is closed silently."""
        self.messages.append(msg)
        if show:
            yield ("mark", "")
            yield ("delta", STUCK)

    def _send_anthropic(self, user_text: str) -> Iterator[tuple[str, str]]:
        """Native Anthropic / Bedrock-Claude path — streams prose token-by-token."""
        self.messages.append({"role": "user", "content": user_text})
        try:
            for r in range(MAX_ROUNDS):
                if self.sandbox.looping():
                    break
                yield ("status", WRITING)
                yield ("mark", "")
                log_prompt_size(self.system, self.messages)
                self._m.prompt(self.system, self.messages)
                text = ""
                with self._streaming(lambda: self.client.messages.stream(
                    model=self.cfg.model,
                    max_tokens=self.cfg.max_tokens,
                    # app mode: the stable system prompt is a cacheable prefix
                    system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}]
                    if self.app else self.system,
                    tools=self._tools,
                    messages=self.messages,
                )) as stream:
                    for chunk in stream.text_stream:
                        text += chunk
                        yield ("delta", chunk)
                    final = stream.get_final_message()
                self._cut = getattr(final, "stop_reason", None) in TRUNCATED
                self._usage_anthropic(self._m, final)
                tool_uses = [b for b in final.content if b.type == "tool_use"]
                if not tool_uses and not text.strip():   # never an empty assistant message (the API rejects it)
                    yield from self._stuck({"role": "assistant", "content": STUCK}, show=r == 0)
                    return
                self.messages.append({"role": "assistant", "content": final.content})
                yield from self._after_message(text, bool(tool_uses))
                if not tool_uses:
                    return
                results = []
                for tu in tool_uses:
                    self._m.tools.append(tu.name)
                    out = self.sandbox.dispatch(tu.name, dict(tu.input))
                    results.append({"type": "tool_result", "tool_use_id": tu.id, "content": out})
                self.messages.append({"role": "user", "content": results})
            yield from self._stuck({"role": "assistant", "content": STUCK})
        except Exception as e:  # surface API/auth errors to the UI, don't crash
            yield ("error", f"{type(e).__name__}: {e}")

    def _send_openai(self, user_text: str) -> Iterator[tuple[str, str]]:
        """OpenAI-compatible path (OpenAI, Gemini, Mistral, Qwen, Kimi, …), streamed.
        Tool calls arrive in pieces keyed by `index`; id/name come once, arguments are
        concatenated — the standard chat-completions streaming contract."""
        if not self.messages:  # seed the system prompt once, as a system message
            self.messages.append({"role": "system", "content": self.system})
        self.messages.append({"role": "user", "content": user_text})
        try:
            oll = ollama.detect(self.cfg)   # stage 3: an Ollama server is spoken to natively (num_ctx, keep_alive)
            for r in range(MAX_ROUNDS):
                if self.sandbox.looping():
                    break
                yield ("status", WRITING)
                yield ("mark", "")
                log_prompt_size(self.system, self.messages)
                self._m.prompt(self.system, self.messages)
                text, ordered = yield from (self._round_ollama(oll) if oll else self._round_openai())
                if not ordered and not text.strip():   # never an empty assistant message
                    yield from self._stuck({"role": "assistant", "content": STUCK}, show=r == 0)
                    return
                assistant: dict = {"role": "assistant", "content": text}
                if ordered:
                    assistant["tool_calls"] = [{"id": c["id"], "type": "function",
                                                "function": {"name": c["name"], "arguments": c["arguments"]}}
                                               for c in ordered]
                self.messages.append(assistant)
                yield from self._after_message(text, bool(ordered))
                if not ordered:
                    return
                for c in ordered:
                    try:
                        args = json.loads(c["arguments"] or "{}")
                    except Exception:
                        args = {}
                    self._m.tools.append(c["name"])
                    out = self.sandbox.dispatch(c["name"], args)
                    self.messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
            yield from self._stuck({"role": "assistant", "content": STUCK})
        except Exception as e:
            yield ("error", f"{type(e).__name__}: {e}")

    def _round_openai(self):
        """One chat.completions stream -> (text, [{id, name, arguments}])."""
        stream = self._oai_stream(model=self.cfg.model, messages=self.messages, tools=self._oai_tools,
                                  max_tokens=self.cfg.max_tokens)
        text, calls, self._cut = "", {}, False
        for chunk in stream:
            self._usage_openai(self._m, chunk)
            if not chunk.choices:
                continue
            if getattr(chunk.choices[0], "finish_reason", None):
                self._cut = chunk.choices[0].finish_reason in TRUNCATED
            d = chunk.choices[0].delta
            if d.content:
                text += d.content
                yield ("delta", d.content)
            for tc in d.tool_calls or []:
                c = calls.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
                c["id"] = tc.id or c["id"]
                if tc.function:
                    c["name"] = tc.function.name or c["name"]
                    c["arguments"] += tc.function.arguments or ""
        return text, [calls[i] for i in sorted(calls)]

    def _round_ollama(self, root: str):
        """One native /api/chat stream -> (text, calls in openai shape). Pre-flight: the prompt nearly fills num_ctx;
        post-flight: the server read far fewer tokens than sent (it truncated) — each noticed once per session."""
        O, ctx = ollama.O, ollama.num_ctx(self.cfg)
        est = ollama.est_tokens(self.messages)
        self._m.ctx = ctx
        if est > O["warn_ratio"] * ctx and "full" not in self._noticed:
            self._noticed.add("full")
            yield ("status", O["notice_full"].format(est=est, ctx=ctx))
        text, ordered, self._cut = "", [], False
        for kind, v in ollama.chat(root, ollama.body(self.cfg, self.messages, self._oai_tools), self.cfg.openai_api_key,
                                   self._live):
            if kind == "delta":
                text += v
                yield ("delta", v)
            elif kind == "discard":   # an orphan </think>: everything so far was reasoning
                text = ""
                yield ("discard", "")
            elif kind == "call":
                self._calls += 1
                ordered.append({"id": f"call_{self._calls}", "name": v["name"],
                                "arguments": json.dumps(v["arguments"], ensure_ascii=False)})
            else:
                self._cut = v.get("done_reason") in TRUNCATED
                got = v.get("prompt_eval_count") or 0
                self._m.usage(v.get("prompt_eval_count"), v.get("eval_count"))
                self._timings(self._m, root, v)
                if got:
                    self._m.prompt_tokens = max(self._m.prompt_tokens or 0, got)
                if got and got < O["cut_ratio"] * est and "cut" not in self._noticed:
                    self._noticed.add("cut")
                    yield ("status", O["notice_cut"].format(got=got, est=est))
        return text, ordered

    def _send_bedrock_converse(self, user_text: str) -> Iterator[tuple[str, str]]:
        """Non-Claude Bedrock models (e.g. Qwen) via boto3 ConverseStream.

        Converse uses its own message shape (content blocks with text / toolUse /
        toolResult) and toolConfig. Requires a Bedrock model that supports Converse tool
        use, or the GM can't read the rules or write saves — pick a tool-calling Qwen tier.
        """
        self.messages.append({"role": "user", "content": [{"text": user_text}]})
        try:
            for r in range(MAX_ROUNDS):
                if self.sandbox.looping():
                    break
                yield ("status", WRITING)
                yield ("mark", "")
                log_prompt_size(self.system, self.messages)
                self._m.prompt(self.system, self.messages)
                resp = self._opened(lambda: self.client.converse_stream(
                    modelId=self.cfg.model,
                    system=[{"text": self.system}],
                    messages=self.messages,
                    toolConfig={"tools": self._bedrock_tools},
                    inferenceConfig={"maxTokens": self.cfg.max_tokens},
                ))
                blocks: dict[int, dict] = {}
                stop = ""
                for ev in resp["stream"]:
                    if "contentBlockStart" in ev:
                        st = ev["contentBlockStart"]
                        tu = st.get("start", {}).get("toolUse")
                        if tu:
                            blocks[st["contentBlockIndex"]] = {"toolUse": {"toolUseId": tu["toolUseId"], "name": tu["name"], "input": ""}}
                    elif "contentBlockDelta" in ev:
                        cd = ev["contentBlockDelta"]
                        b = blocks.setdefault(cd["contentBlockIndex"], {"text": ""})
                        delta = cd.get("delta", {})
                        if "text" in delta:
                            b["text"] = b.get("text", "") + delta["text"]
                            yield ("delta", delta["text"])
                        elif "toolUse" in delta and "toolUse" in b:
                            b["toolUse"]["input"] += delta["toolUse"].get("input", "")
                    elif "messageStop" in ev:
                        stop = ev["messageStop"].get("stopReason", "")
                    elif "metadata" in ev:
                        u = ev["metadata"].get("usage") or {}
                        self._m.usage(u.get("inputTokens"), u.get("outputTokens"))
                content = []
                for i in sorted(blocks):
                    b = blocks[i]
                    if "toolUse" in b:
                        try:
                            b["toolUse"]["input"] = json.loads(b["toolUse"]["input"] or "{}")
                        except Exception:
                            b["toolUse"]["input"] = {}
                    content.append(b)
                self._cut = stop in TRUNCATED
                text = "".join(b.get("text", "") for b in content)
                tool_uses = [b["toolUse"] for b in content if "toolUse" in b]
                content = [b for b in content if "toolUse" in b or b.get("text", "").strip()]
                if not content:   # never an empty assistant message (Converse rejects the next call)
                    yield from self._stuck({"role": "assistant", "content": [{"text": STUCK}]}, show=r == 0)
                    return
                self.messages.append({"role": "assistant", "content": content})
                yield from self._after_message(text, stop == "tool_use" and bool(tool_uses))
                if stop != "tool_use" or not tool_uses:
                    return
                results = []
                for tu in tool_uses:
                    self._m.tools.append(tu["name"])
                    out = self.sandbox.dispatch(tu["name"], dict(tu.get("input", {})))
                    results.append({"toolResult": {"toolUseId": tu["toolUseId"],
                                                   "content": [{"text": out}]}})
                self.messages.append({"role": "user", "content": results})
            yield from self._stuck({"role": "assistant", "content": [{"text": STUCK}]})
        except Exception as e:
            # Converse needs user/assistant alternation: a failed call must not leave the history ending on a user
            # message (the next turn would be rejected too)
            if self.messages and self.messages[-1]["role"] == "user":
                self.messages.append({"role": "assistant", "content": [{"text": STUCK}]})
            yield ("error", f"{type(e).__name__}: {e}")


def _filter_check() -> None:
    """SaveFilter story tidy (paid run 12-16), every chunking: a planning note before a --- rule goes, a heading loses
    its turn id, real prose / markers unchanged. Twin: rust engine::tests::save_filter_story_tidy."""
    cases = [("Good, Qin Shou is ready. Now for the world.\n\n---\n\nA petal drifts.\n\nMore.\n", "A petal drifts.\n\nMore.\n"),
             ("## T0004 – A Slow Morning\n\nYou sit.\n", "## A Slow Morning\n\nYou sit.\n"),
             ("You sit.\n\n### T0005\nRain.\n", "You sit.\n\nRain.\n"),
             ("## T-Rex Hunt\n\nRain.\n\n---\n", "## T-Rex Hunt\n\nRain.\n\n---\n"),
             ("Rain.\n\nThe gate opens.\n\n---\nEnd.\n", "Rain.\n\nThe gate opens.\n\n---\nEnd.\n"),
             ("Short.\n", "Short.\n"), ("Short.", "Short."),
             ("Done.\n@@SAVE\n@@FILE a/S.md\nb\n@@END\n", "Done.\n")]
    for text, want in cases:
        for cut in range(1, len(text)):
            f = SaveFilter()
            got = f.feed(text[:cut]) + f.feed(text[cut:]) + f.finish()
            assert got == want, (text, cut, got)
    for text in ("A\n```\ncode\n```\nB\n", "A\n```\n@@ talk\n", "A line.\nTalk of @@SAVE mid-line.\n"):
        for cut in range(1, len(text)):   # prose of more than one line is never held (feed alone shows it: rust twin)
            f = SaveFilter()
            assert f.feed(text[:cut]) + f.feed(text[cut:]) == text, (text, cut)
    f = SaveFilter()   # each message decides its own first paragraph
    assert f.feed("Plan.\n\n---\n\nA.\n\nB.\n") + f.finish() + f.feed("Note.\n\n***\nC.\n") + f.finish() == "A.\n\nB.\nC.\n"
    print("save filter tidy ok")


if __name__ == "__main__":
    _filter_check()
