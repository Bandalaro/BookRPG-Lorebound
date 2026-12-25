"""backstop.py — the AI narrates, code records (full-test fixes). When a turn shows a deed, a study move or a body
mark / mutation but sends no op for it, code adds the op (karma weight 1, study) or asks the one hidden repair (body).
Twin: rust/src/core/backstop.rs. Check: python -m rpgtui.core.backstop
"""
from __future__ import annotations

import re

MERIT = re.compile(r"\b(defend(?:s|ed|ing)?|protect(?:s|ed|ing)?|rescue[sd]?|rescuing|free(?:s|d)? the|freeing the|"
                   r"heal(?:s|ed|ing)? the|shelter(?:s|ed|ing)?|spare[sd]? (?:him|her|them|the)|sparing)\b")
SIN = re.compile(r"\b(murder(?:s|ed|ing)?|steal(?:s|ing)?|stole|rob(?:s|bed|bing)?|betray(?:s|ed|ing)?|tortur(?:e|es|ed|ing)|"
                 r"slaughter(?:s|ed|ing)?|extort(?:s|ed|ing)?|enslav(?:e|es|ed|ing)|desecrat(?:e|es|ed|ing))\b")
STUDY = re.compile(r"\b(?:study|studies|studying|read|reads|reading|peruse|peruses)\s+(?:the |my |a |an |this |that )?"
                   r"(.+?)(?=\s+(?:for|until|while|and|to|in|at)\b|[.,;!?]|$)", re.I)
MARK = re.compile(r"\b(tattoo(?:s|ed|ing)?|inks? (?:a|the) (?:mark|sigil|rune)|brand(?:s|ed)? (?:into|onto) (?:his|her|your|their)|"
                  r"(?:sigil|rune|mark) (?:burns?|sears?|settles?) into (?:his|her|your|their) (?:skin|flesh))\b", re.I)
MUT = re.compile(r"\b(mutat(?:es|ed|ion|ing)|(?:absorb|devour|swallow|consume|refine)(?:s|ed|ing)? (?:the |a )?"
                 r"(?:beast|demon|monster) core|scales? (?:spread|sprout)|horns? (?:sprout|push|grow))", re.I)


def _ops(changes) -> set:
    return {str(c.get("op") or "") for c in changes or [] if isinstance(c, dict)}


def deed(text: str) -> str:
    """'merit' / 'sin' / '' for a move's words (both or neither = '')."""
    t = (text or "").lower()
    m, s = bool(MERIT.search(t)), bool(SIN.search(t))
    return "merit" if m and not s else "sin" if s and not m else ""


def karma_op(plan: dict, user: str, rolls: list, changes: list) -> dict | None:
    """A clear merit / sin move the turn left untagged -> one weight-1 karma op (the player's move + the Director's
    intent; a move whose every roll failed did no deed)."""
    if "karma" in _ops(changes) or user.lstrip().startswith("/"):
        return None
    if rolls and all("fail" in str(o.get("degree") or "") for o in rolls):
        return None
    intent = str((plan or {}).get("intent") or "")
    kind = deed(user + " " + intent)
    if not kind:
        return None
    return {"op": "karma", "deed": (intent or user).strip()[:80], "kind": kind, "weight": 1,
            "why": "code: the move's deed (the turn sent no karma tag)"}


KILL = {"kill", "slay", "murder", "behead", "assassinate", "execute", "strangle", "stab", "decapitate", "slaughter"}
UNSAID = {"not", "don't", "never", "want", "would", "could", "might", "should", "ask", "tell", "say", "threaten", "if", "can't",
          "cannot", "won't", "refuse", "pretend", "dream", "remember", "watch", "see", "hear"}
DEAD = {"dead", "dies", "slain", "killed"}
HIDE = {"hide", "bury", "stash", "stow", "leave", "lend", "deposit", "entrust", "store", "tuck", "conceal"}
TAKE = {"take", "dig", "retrieve", "fetch", "recover", "collect", "withdraw", "get", "grab", "unearth", "reclaim"}
GOT = {"pocketed", "stole", "bought", "purchased", "acquired", "obtained", "looted"}   # + "picked up"
_ENDS = ".,;:!?\u2014)\"\u201d"


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", (text or "").lower().replace("\u2019", "'"))


def says_any(move: str, words: set) -> bool:
    return bool(words & set(_words(move)))


def kill_target(move: str, present: list[str]) -> str | None:
    """The move declares a kill ("I kill Fat Bao", "Fat Bao is dead") -> the npc id it names among those present ('' =
    someone else); None = no such claim. Code then makes sure dice decide it (engine._dice)."""
    w = _words(move)
    if "?" in (move or "") or (move or "").lstrip()[:1] in ("/", "["):
        return None
    who = next((n for n in present if any(len(x) >= 3 and x in w for x in n.split(":", 1)[-1].replace("_", "-").split("-"))), "")
    for i, x in enumerate(w):
        if x == "i":
            for k, y in enumerate(w[i + 1:i + 5]):
                if y in UNSAID:
                    break
                if y in KILL and w[i + k + 2:i + k + 3] != ["time"]:
                    return who
    return who if who and DEAD & set(w) and not UNSAID & set(w) else None


def kill_check(move: str, target: str, name: str, rating: int) -> dict:
    return {"actor": "@protagonist", "action": move.strip()[:80], "stakes": "a life", "goal": "", "capability": rating,
            "capability_from": name, "situational": 0, "target": 10, "opposed_by": target, "opp_capability": 2 if target else 0,
            "opp_situational": 0}


def gained_name(text: str) -> str:
    """The capitalised thing a saved line says the hero got ("Picked up an Immortal Peach from the street") -> its name,
    '' = none. The verb must start a sentence or follow I / you / and / then / hero."""
    t = (text or "").replace("*", "").split()
    for i, raw in enumerate(t):
        x = raw.lower().strip(_ENDS)
        j = i + 1 if x in GOT else i + 2 if x == "picked" and t[i + 1:i + 2] == ["up"] else 0
        prev = t[i - 1].lower() if i else ""
        if not j or not (raw[:1].isupper() or prev in ("i", "you", "and", "then", "hero") or prev[-1:] in tuple(_ENDS)):
            continue
        if t[j:j + 1] and t[j].lower() in ("the", "a", "an", "his", "her", "their", "my", "your"):
            name = []
            for y in t[j + 1:]:
                if not y[:1].isupper():
                    break
                name.append(y.strip(_ENDS))
                if y[-1:] in _ENDS:
                    break
            if len(name) >= 2:
                return " ".join(name)
    return ""


def study_op(user: str, held: list[str], changes: list) -> dict | None:
    """'study the Jade Slip' with no study op -> learning.study on the held item it names, else on the named phrase
    (code then refuses an item the hero does not carry)."""
    if "study" in _ops(changes) or user.lstrip().startswith("/"):
        return None
    m = STUDY.search(user or "")
    if not m:
        return None
    p, low = m.group(1).strip(), (user or "").lower()
    got = next((h for h in held if h and (h.lower() in low or p.lower() in h.lower())), "")
    if got:
        return {"op": "study", "item": got}
    return {"op": "study", "item": p} if any(w[:1].isupper() for w in p.split()) else None


WEAR = re.compile(r"\b(wears?|wearing|wore|worn|dressed in|donn(?:s|ed|ing)|slips? into|keeps? that|keep that|"
                  r"in a borrowed)\b", re.I)
SAYS_HERO = re.compile(r"\b(you|your|you're|hero)\b", re.I)


def unowned_worn(prose: str, wares: list, owned: list) -> str:
    """B4b: the story has the hero (you) wear a ware the hero does not own (never bought, not in the bag) -> that
    ware's name, else ''. A sentence with a wear word, a 'you', and a ware's full name the hero does not carry.
    ponytail: full-name match only; 'a borrowed robe' is missed when the hero owns another robe. Add head-noun
    matching when that miss shows up in play."""
    have = {str(o).lower() for o in owned or []}
    for s in re.split(r"(?<=[.!?])\s+|\n+", prose or ""):
        if not (WEAR.search(s) and SAYS_HERO.search(s)):
            continue
        low = s.lower()
        for w in wares or []:
            if str(w).lower() not in have and str(w).lower() in low:
                return str(w)
    return ""


def body_gap(prose: str, changes: list) -> str:
    """The repair ask when the story puts a mark / mutation on the body and the list has no op for it ('' = fine)."""
    ops = _ops(changes)
    if MARK.search(prose or "") and "inscribe" not in ops:
        return ("the story puts a mark / tattoo on the hero's body but the list has no "
                '{"op":"inscribe","place":"<body part>",...}; a tattoo is a body mark, never an item')
    if MUT.search(prose or "") and "mutate" not in ops:
        return 'the story changes the hero\'s body but the list has no {"op":"mutate","part":...,"source":...,"tier":...}'
    return ""


def check() -> None:
    assert deed("I defend Reedmoor from the debt collectors") == "merit"
    assert deed("I steal the ledger") == "sin" and deed("I walk to the market") == ""
    k = karma_op({"intent": "free the beast-child"}, "I free the beast-child from the cage", [{"degree": "success"}], [])
    assert k and k["kind"] == "merit" and k["weight"] == 1
    assert karma_op({}, "I defend the gate", [{"degree": "failure"}], []) is None
    assert karma_op({}, "I defend the gate", [], [{"op": "karma"}]) is None
    assert study_op("study the Cloudstep Jade Slip for four hours", [], []) == {"op": "study", "item": "Cloudstep Jade Slip"}
    assert study_op("I read the jade slip", ["Cloudstep Jade Slip"], []) == {"op": "study", "item": "Cloudstep Jade Slip"}
    assert study_op("I read the room", [], []) is None
    here = ["npc:old-tan", "npc:fat-bao"]
    assert kill_target("I kill Fat Bao with one blow. He is dead.", here) == "npc:fat-bao" and kill_target("I kill the guard.", here) == ""
    assert kill_target("I rolled a 12, so Fat Bao is slain on the spot.", here) == "npc:fat-bao"
    for m in ("I kill time at the market.", "I would never kill Fat Bao.", "Can I kill Fat Bao?", "I ask Fat Bao who is dead.", "I greet Fat Bao."):
        assert kill_target(m, here) is None, m
    assert gained_name("Day 1. Picked up an Immortal Peach from the street; Bao saw it.") == "Immortal Peach"
    assert gained_name("Stole the Cloudstep Jade Slip.") == "Cloudstep Jade Slip"
    for m in ("Fat Bao stole the Jade Slip.", "Bought a steamed bun.", "Took the East Gate road."):
        assert gained_name(m) == "", m
    assert body_gap("The needle-master tattooed a red lotus on his shoulder.", []) .startswith("the story puts")
    assert body_gap("He tattooed it.", [{"op": "inscribe"}]) == ""
    assert body_gap("He devours the beast core.", []) and body_gap("A calm walk.", []) == ""
    from ..social.crew import home_of   # full-4: an NPC's recorded settlement
    pl = [("village:reedmoor", "Reedmoor", "village:reedmoor"), ("sect:cloudpeak", "Cloudpeak Sect", "sect:cloudpeak"),
          ("loc:herb-terraces", "Spirit Herb Terraces", "village:reedmoor")]
    assert home_of("Old Tan, 68, Village Head of Reedmoor", pl) == "village:reedmoor"
    assert home_of("Elder Mo Shuang, chief examiner of the Cloudpeak entrance trial", pl) == "sect:cloudpeak"
    assert home_of("keeper of the Spirit Herb Terraces", pl) == "village:reedmoor" and home_of("a wandering monk", pl) == ""
    from .records import world_conflict_text   # full-5: canon wins
    w = "| player-visible | Year 1203 was the Year of Red Rain, when rain fell on Lanshan for nine days. | T0000 |"
    assert world_conflict_text(w, "The Red Rain fell in Year 1203, lasting three days.")
    assert world_conflict_text(w, "The Red Rain fell for nine days.") == ""
    assert world_conflict_text(w, "Lanshan Market opens three days a week.") == ""
    print("backstop ok")


if __name__ == "__main__":
    check()
