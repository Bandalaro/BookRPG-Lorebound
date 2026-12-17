"""Stage 4A of app-driven turns (docs/features/app-driven-turns.md): the pure pieces of the three-role turn
pipeline PLAN -> (app dice) -> NARRATE -> BOOKKEEP. No network, no engine. Prompts, schema and the
role -> rules-parts map live in data/pipeline.json, shared with rust/src/core/pipeline.rs (include_str!).

parts(role)                       rules parts for Sandbox.rules(), in order
build_messages(role, rules, ...)  [system, user] chat messages for one role
parse_plan(text)                  (plan, "") | (None, error)  -- fences / <think> / trailing prose tolerated
repair_prompt(bad_text, error)    the one plan-repair user message
seed_from(text)                   FNV-1a seed (skill engine prng.mjs seedFrom)
roll_checks(plan, seed, cursor)   outcomes of the plan's checks, rolled by the app
dice_line(outcome)                "[roll 9 — success]" (WRAPPER FORMATTING roll line; gmtext/loader read it)
outcomes_text(outcomes)           the DICE section NARRATE / BOOKKEEP read
schema_for(server)                Ollama `format` / OpenAI `response_format` payload, else None
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..ai import prompts

DATA = Path(__file__).parent.parent / "data"
P = prompts.resolve_tree(json.loads((DATA / "pipeline.json").read_text(encoding="utf-8")))
SCHEMA = P["plan_schema"]
M32 = 0xFFFFFFFF


def parts(role: str) -> list[str]:
    return P["roles"][role]["parts"]


def _dumps(v) -> str:
    """Compact, sorted keys: byte-identical to serde_json::to_string (BTreeMap) in the Rust twin."""
    return json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def fill(template: str, values: dict) -> str:
    """{name} -> values[name] in ONE pass (substituted text is never re-scanned); unknown names stay."""
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), template)


def build_messages(role: str, rules: str, player: str = "", memory: str = "", plan: dict | None = None,
                   outcomes: list | None = None, scene: str = "", rng: str = "") -> list[dict]:
    """rng: the RNG note BOOKKEEP saves (rng_note); other roles ignore it."""
    t = P["templates"][role]
    v = {"rules": rules, "schema": _dumps(SCHEMA), "formatting": P["formatting"], "player": player,
         "memory": memory, "plan": _dumps(plan or {}), "outcomes": outcomes_text(outcomes or []), "scene": scene,
         "rng": rng}
    return [{"role": "system", "content": fill(t["system"], v)}, {"role": "user", "content": fill(t["user"], v)}]


# ------------------------------------------------------------------ plan parse + validate
def _validate(v, s: dict, path: str) -> str:
    """'' when v matches schema s (the subset pipeline.json uses: type/enum/required/properties/items).
    Extra keys are ignored (lenient); missing required keys are errors."""
    ty = s["type"]
    if ty == "object":
        if not isinstance(v, dict):
            return f"{path}: expected object"
        for k in s["required"]:
            if k not in v:
                return f"{path}.{k}: missing"
            err = _validate(v[k], s["properties"][k], f"{path}.{k}")
            if err:
                return err
        return ""
    if ty == "array":
        if not isinstance(v, list):
            return f"{path}: expected array"
        for i, x in enumerate(v):
            err = _validate(x, s["items"], f"{path}[{i}]")
            if err:
                return err
        return ""
    ok = {"string": lambda: isinstance(v, str), "boolean": lambda: isinstance(v, bool),
          "integer": lambda: isinstance(v, int) and not isinstance(v, bool)}[ty]()
    if not ok:
        return f"{path}: expected {ty}"
    if "enum" in s and v not in s["enum"]:
        return f"{path}: must be one of {', '.join(s['enum'])}"
    return ""


def _object_at(t: str, i: int) -> str | None:
    """The balanced {...} starting at t[i] (string-aware), or None if it never closes."""
    depth, in_str, esc = 0, False, False
    for j in range(i, len(t)):
        c = t[j]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return t[i:j + 1]
    return None


# a missing check target = standard difficulty; an unreadable knowledge class = gm-secret (the safe side: never shown
# to the player, never handed to the hero), never the enum's first value (player-visible)
DEFAULTS = {"target": 10, "mode": "PLAY", "firewall": "ok", "class": "gm-secret", "action_kind": "other",   # other: a plan without a kind still costs time
            "check": -1, "use": True}   # skill_acts: no check index = none (not check 0); a use is a use


def coerce(v, s: dict, path: str, notes: list):
    """Lenient repair toward the schema, so one missing or mistyped field does not cost the whole plan: missing
    required keys get a default (DEFAULTS by name, else "" / [] / 0 / false / the first enum value), digit strings
    become integers, a bad enum value becomes its case-insensitive match or the first value, a single object where
    an array belongs becomes a one-item array. Every change is noted ("plan.checks[0].target: default")."""
    ty, name = s["type"], path.rsplit(".", 1)[-1]
    if ty == "object":
        if not isinstance(v, dict):
            notes.append(f"{path}: replaced")
            v = {}
        out = dict(v)
        for k in s["required"]:
            sub_s = s["properties"][k]
            if k not in out:
                notes.append(f"{path}.{k}: default")
                out[k] = _default(sub_s, k)
            out[k] = coerce(out[k], sub_s, f"{path}.{k}", notes)
        return out
    if ty == "array":
        if isinstance(v, dict):
            notes.append(f"{path}: wrapped")
            v = [v]
        if not isinstance(v, list):
            notes.append(f"{path}: replaced")
            return []
        return [coerce(x, s["items"], f"{path}[{i}]", notes) for i, x in enumerate(v)]
    if ty == "integer":
        if isinstance(v, bool) or not isinstance(v, int):
            try:
                n = int(float(str(v).strip().lstrip("+")))
            except (ValueError, OverflowError):   # "inf" / "nan" too
                notes.append(f"{path}: default")
                return _default(s, name)
            notes.append(f"{path}: integer")
            return n
        return v
    if ty == "boolean":
        if not isinstance(v, bool):
            notes.append(f"{path}: boolean")
            return str(v).strip().lower() in ("true", "yes", "1")
        return v
    if not isinstance(v, str):
        notes.append(f"{path}: string")
        v = "" if v is None else (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v))
    if "enum" in s and v not in s["enum"]:
        from .records import ascii_text   # GM typography in an enum value ('character‑known') -> ASCII first; lazy import
        hit = next((e for e in s["enum"] if e.lower() == ascii_text(v).strip().lower()), None)
        notes.append(f"{path}: enum")
        return hit or _default(s, name)
    return v


def _default(s: dict, name: str):
    if name in DEFAULTS and (s["type"] != "string" or "enum" not in s or DEFAULTS[name] in s["enum"]):
        return DEFAULTS[name]
    if "enum" in s:
        return s["enum"][0]
    if s["type"] == "object":
        return coerce({}, s, name, [])
    return {"string": "", "array": [], "integer": 0, "boolean": False}[s["type"]]


def parse_plan(text: str, notes: list | None = None) -> tuple[dict | None, str]:
    """The first {...} in the reply that parses as JSON, repaired toward the plan schema (`coerce`; what it changed is
    appended to `notes`). Code fences and prose around it are skipped; a <think> block is dropped first. Only a reply
    with no JSON object at all is an error now."""
    k = text.rfind("</think>")
    t = text[k + len("</think>"):] if k >= 0 else text
    first_err = ""
    # ponytail: tries each '{' in turn (quadratic on brace-heavy junk); replies are a few KB, fine.
    for i, c in enumerate(t):
        if c != "{":
            continue
        obj = _object_at(t, i)
        if obj is None:
            first_err = first_err or "unclosed JSON object"
            continue
        try:
            plan = json.loads(obj)
        except ValueError as e:
            first_err = first_err or f"invalid JSON: {e}"
            continue
        if not isinstance(plan, dict):
            first_err = first_err or "the JSON is not an object"
            continue
        fixed: list = []
        plan = coerce(plan, SCHEMA, "plan", fixed)
        err = _validate(plan, SCHEMA, "plan")
        if notes is not None:
            notes += fixed
        return (None, err) if err else (plan, "")
    return None, first_err or "no JSON object found"


def repair_prompt(bad_text: str, error: str) -> str:
    bad = bad_text[:P["repair_bad_chars"]]
    return fill(P["repair"], {"error": error, "bad": bad})


def schema_once(msgs: list[dict], schema: dict) -> list[dict]:
    """token-cuts.md cut 6: the request carries the schema as structured output (Ollama format, OpenAI
    response_format, Bedrock forced tool), so its copy in the prompt text becomes one short line."""
    s, note = _dumps(schema), P["schema_attached"]
    return [dict(m, content=m["content"].replace(s, note)) if isinstance(m.get("content"), str) else m for m in msgs]


def schema_for(server: str, schema: dict | None = None, name: str = "turn_plan"):
    """Structured-output payload: 'ollama' -> the `format` value; 'openai' -> `response_format`; else None
    (Anthropic / Bedrock: parse + one repair retry). schema: another JSON schema (the crew's cast agents)."""
    schema = SCHEMA if schema is None else schema
    if server == "ollama":
        return schema
    if server == "openai":
        return {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}
    return None


# ------------------------------------------------------------------ dice (app-side resolution)
# The skill's own engine RNG (skills/rpg-engine/engine/lib/prng.mjs, "mirrors the real engine's prng.ts";
# resolution §1: "its Mulberry32 stream replaces the ledger"): Mulberry32 over the seed, one draw per die,
# die = 1 + floor(u * sides); rng_cursor = draws so far. Integer-only here so Python and Rust agree.
def seed_from(text: str) -> int:
    """prng.mjs seedFrom: FNV-1a over UTF-16 code units (JS charCodeAt)."""
    h = 2166136261
    b = text.encode("utf-16-le")
    for i in range(0, len(b), 2):
        h = ((h ^ (b[i] | b[i + 1] << 8)) * 16777619) & M32
    return h


def _imul(a: int, b: int) -> int:
    return (a * b) & M32


class Mulberry32:
    def __init__(self, seed: int, cursor: int = 0):
        self.a = seed & M32
        for _ in range(cursor):
            self.next()

    def next(self) -> int:
        self.a = (self.a + 0x6D2B79F5) & M32
        a = self.a
        t = _imul(a ^ (a >> 15), a | 1)
        t = ((t + _imul(t ^ (t >> 7), t | 61)) & M32) ^ t
        return t ^ (t >> 14)

    def d6(self) -> int:
        return ((self.next() * 6) >> 32) + 1


def degree(margin: int) -> str:
    """resolution §3 Degrees of success (= engine lib/resolution.mjs degreeOf). 'catastrophic' is
    profile-permitted only, so the app never assigns it."""
    if margin >= 5:
        return "exceptional success"
    if margin >= 0:
        return "full success"
    if margin >= -3:
        return "partial success"        # success-at-cost when the fiction supports it
    return "failure"                    # failure with consequence


def _clamp3(n: int) -> int:
    return max(-3, min(3, n))           # resolution §2: SITUATIONAL is bounded to ±3 total


def roll_checks(plan: dict, seed: int, cursor: int = 0) -> list[dict]:
    """resolution §2 the check: RESULT = 2d6 + CAPABILITY + SITUATIONAL vs T, margin = RESULT - T.
    §8 opposed (opposed_by set): both sides roll 2d6 + cap + sit, the higher total wins, the margin sets
    severity, a tie is a complication. Dice drawn in plan order: actor 2d6, then opponent 2d6.
    rng_cursor after = cursor + sum(len(o['dice']) + len(o['opp_dice']))."""
    rng, out = Mulberry32(seed, cursor), []
    for c in plan.get("checks", []):
        dice = [rng.d6(), rng.d6()]
        sit = _clamp3(c["situational"])
        total = sum(dice) + c["capability"] + sit
        o = {"actor": c["actor"], "action": c["action"], "stakes": c["stakes"], "dice": dice,
             "capability": c["capability"], "situational": sit, "target": c["target"], "total": total,
             "opposed_by": c["opposed_by"], "opp_dice": [], "opp_total": 0}
        if c["opposed_by"]:
            od = [rng.d6(), rng.d6()]
            osit = _clamp3(c["opp_situational"])
            o.update(opp_dice=od, opp_capability=c["opp_capability"], opp_situational=osit,
                     opp_total=sum(od) + c["opp_capability"] + osit)
            o["margin"] = total - o["opp_total"]
            o["degree"] = "complication" if o["margin"] == 0 else degree(o["margin"])
        else:
            o["margin"] = total - c["target"]
            o["degree"] = degree(o["margin"])
        out.append(o)
    return out


def dice_line(o: dict) -> str:
    """The WRAPPER FORMATTING roll line: total and outcome only, never the formula."""
    short = "success" if o["degree"] == "full success" else o["degree"]
    return f"[roll {o['total']} — {short}]"


_DEGREES = ("exceptional success", "full success", "partial success", "failure", "success")


def clean_rolls(text: str) -> str:
    """test 1c: a roll line copied with its math from DICE ("[roll 10 — partial success] @protagonist: haggle — 2d6
    1+5, capability 3, situational +1, total 10 vs ...") -> the plain dice line; a math line with no [roll ...] part
    becomes one from its total + degree (or goes). The story keeps only what the badge shows. Twin: rust
    pipeline::clean_rolls."""
    out = []
    for ln in text.split("\n"):
        low = ln.lower()
        if "2d6" in low and "capability" in low and "situational" in low and "total" in low:
            i = ln.find("[roll")
            j = ln.find("]", i) if i >= 0 else -1
            if j > 0:
                ln = ln[i:j + 1]
            else:
                t = re.search(r"total (-?\d+)", low)
                d = next((x for x in _DEGREES if x in low), "")
                ln = f"[roll {t.group(1)} — {'success' if d == 'full success' else d}]" if t and d else ""
        out.append(ln)
    return "\n".join(out)


_ROLL = re.compile(r"\[roll\s+-?\d+\s*[—–-]+\s*([^\]]*)\]", re.I)


def _klass(degree: str) -> str:
    d = degree.lower()
    return "fail" if "fail" in d else "mixed" if ("partial" in d or "complication" in d) else "win"


def sync_rolls(text: str, outcomes: list[dict]) -> tuple[str, bool]:
    """The app's dice rule the story (the single call's model writes its own roll tags and gets the sums wrong): each
    [roll ...] tag, in order, becomes the code roll's dice_line; tags past the code rolls go; code rolls the story never
    tagged close it. -> (text, clash): clash = a tag whose outcome class (win / mixed / fail) differed from the code
    roll, so the prose narrates the wrong result (the scene fix then rewrites it). Twin: rust pipeline::sync_rolls."""
    lines, used, clash = [dice_line(o) for o in outcomes], 0, False

    def sub(m):
        nonlocal used, clash
        if used >= len(lines):
            return ""
        clash = clash or _klass(m.group(1)) != _klass(outcomes[used]["degree"])
        used += 1
        return lines[used - 1]
    out = _ROLL.sub(sub, text)
    if used < len(lines):
        out = out.rstrip() + "\n\n" + "\n".join(lines[used:])
    return re.sub(r"\n{3,}", "\n\n", out).strip(), clash


def is_recall(move: str) -> bool:
    """engine-fixes-2026-12-15.md (paid GUI round 1): the move asks what the hero remembers of their own past ("What
    exactly did Fat Bao tell me ...?"): ends with ?, no quote mark, a question word first, a past word, a self word, no
    you / your (a question put to someone in the scene). Word sets from pipeline.json recall (rust regex: no lookarounds).
    Twin: rust pipeline::is_recall."""
    R, t = P["recall"], (move or "").strip()
    w = re.findall(r"[a-z0-9]+", t.lower())
    return (t.endswith("?") and not any(q in t for q in R["quotes"]) and bool(w) and w[0] in R["starts"]
            and any(x in R["past"] for x in w) and any(x in R["self"] for x in w) and not any(x in R["other"] for x in w))


def drawn(outcomes: list[dict]) -> int:
    """Dice the app drew for these outcomes (rng_cursor advances by this)."""
    return sum(len(o["dice"]) + len(o["opp_dice"]) for o in outcomes)


def rng_note(before: int, outcomes: list[dict]) -> str:
    n = drawn(outcomes)
    return fill(P["rng"], {"before": str(before), "drawn": str(n), "after": str(before + n)})


def outcomes_text(outcomes: list[dict]) -> str:
    if not outcomes:
        return P["no_rolls"]
    lines = []
    for o in outcomes:
        a, b = o["dice"]
        vs = f"T{o['target']}"
        if o["opposed_by"]:
            x, y = o["opp_dice"]
            vs = (f"{o['opposed_by']} {o['opp_total']} (2d6 {x}+{y}, capability {o['opp_capability']}, "
                  f"situational {o['opp_situational']:+d})")
        line = (f"{dice_line(o)} {o['actor']}: {o['action']} — 2d6 {a}+{b}, capability {o['capability']}, "
                f"situational {o['situational']:+d}, total {o['total']} vs {vs}, margin {o['margin']:+d}, "
                f"{o['degree']}.")
        lines.append(line + (f" Stakes: {o['stakes']}" if o["stakes"] else ""))
    return "\n".join(lines)


# ------------------------------------------------------------------ check
def check() -> None:
    v = json.loads((DATA / "pipeline_vectors.json").read_text(encoding="utf-8"))
    # Mulberry32 + seedFrom against the skill engine's prng.mjs (node-generated)
    for case in v["mulberry32"]:
        r = Mulberry32(case["seed"])
        assert [r.next() for _ in case["u32"]] == case["u32"], case
    for case in v["seed_from"]:
        assert seed_from(case["text"]) == case["seed"], case
        r = Mulberry32(case["seed"], 3)
        assert [r.d6(), r.d6()] == case["roll42"], case     # prng.mjs roll(seed, cursor 3, 2, 6)
    # roll vectors (shared with Rust)
    for case in v["rolls"]:
        got = roll_checks({"checks": case["checks"]}, case["seed"], case["cursor"])
        for g, e in zip(got, case["expect"], strict=True):
            for key, val in e.items():
                assert g[key] == val, (case["name"], key, g[key], val)
        assert outcomes_text(got) == case["text"], (case["name"], outcomes_text(got))
    # same seed + cursor -> same dice; cursor skips draws
    plan = {"checks": v["rolls"][0]["checks"]}
    assert roll_checks(plan, 7) == roll_checks(plan, 7)
    r = Mulberry32(7)
    r.d6(), r.d6()
    assert roll_checks(plan, 7, 2)[0]["dice"] == [r.d6(), r.d6()]
    # degree bands (resolution §3) + situational clamp (§2)
    assert [degree(m) for m in (6, 5, 4, 0, -1, -3, -4)] == ["exceptional success", "exceptional success",
            "full success", "full success", "partial success", "partial success", "failure"]
    assert _clamp3(9) == 3 and _clamp3(-5) == -3
    # dice_line: the format gmtext.dice / loader.roll read
    from ..ui import gmtext
    for o, line in [({"total": 9, "degree": "full success"}, "[roll 9 — success]"),
                    ({"total": 15, "degree": "exceptional success"}, "[roll 15 — exceptional success]"),
                    ({"total": 4, "degree": "failure"}, "[roll 4 — failure]")]:
        assert dice_line(o) == line and gmtext.dice(line)[0] == str(o["total"]), line
    assert gmtext.dice("[roll 8 — partial success]") == ("8", "PARTIAL SUCCESS")
    # test 1c: roll math copied into the story -> the dice line only (rust pipeline::tests::clean_rolls_twin)
    leak = ("a\n[roll 10 — partial success] @protagonist: haggle — 2d6 1+5, capability 3, situational +1, total 10 vs "
            "npc:fat-bao 11 (2d6 3+2, capability 4, situational +2), margin -1, partial success. Stakes: x\n"
            "@protagonist: sneak — 2d6 4+1, capability 6, situational +1, total 12 vs T11, margin +1, full success.\n"
            "2d6 capability, situational, total: no numbers\nShe has capability 3.")
    assert clean_rolls(leak) == "a\n[roll 10 — partial success]\n[roll 12 — success]\n\nShe has capability 3.", \
        clean_rolls(leak)
    # sync_rolls: the model's tags become the code rolls; a duplicate goes; a wrong class is a clash
    win = {"total": 13, "degree": "full success"}
    assert sync_rolls("A [roll 8 — failure]: b.\n[roll 8 — failure]", [win]) == ("A [roll 13 — success]: b.", True)
    assert sync_rolls("A.", [win]) == ("A.\n\n[roll 13 — success]", False)
    assert sync_rolls("A [roll 9 — success] b.", []) == ("A  b.", False)
    # is_recall (paid GUI round 1): the hero's own past is memory, never a roll; a question to an NPC / a deed is not
    for text, want in v["is_recall"]:
        assert is_recall(text) is want, (text, want)

    # parse_plan
    good = json.dumps(v["plan"])
    assert parse_plan(good) == (v["plan"], "")
    assert parse_plan("```json\n" + good + "\n```")[0] == v["plan"]
    assert parse_plan("<think>maybe {x}</think>Here is the plan:\n" + good + "\nHope that helps {ok}.")[0] == v["plan"]
    assert parse_plan("note {not json} then " + good)[0] == v["plan"], "skips a non-JSON brace"
    assert parse_plan("no json here") == (None, "no JSON object found")
    assert parse_plan('{"mode": "PLAY", ')[1] == "unclosed JSON object"
    assert parse_plan("{'mode': 'PLAY'}")[1].startswith("invalid JSON")
    # lenient: one bad field never costs the plan; every repair is noted
    notes: list = []
    p, err = parse_plan(json.dumps(dict(v["plan"], mode="FIGHT")), notes)
    assert err == "" and p["mode"] == "PLAY" and notes == ["plan.mode: enum"], (err, notes)
    assert parse_plan(json.dumps(dict(v["plan"], mode="dialogue")))[0]["mode"] == "DIALOGUE", "case-insensitive enum"
    bad = json.loads(good)
    bad["checks"][0]["target"] = "10"
    notes = []
    assert parse_plan(json.dumps(bad), notes)[0]["checks"][0]["target"] == 10 and notes == ["plan.checks[0].target: integer"]
    bad["checks"][0]["target"] = True
    assert parse_plan(json.dumps(bad))[0]["checks"][0]["target"] == 10, "bool is not an integer: default T10"
    bad = json.loads(good)
    del bad["scene"]["backdrop"]
    del bad["checks"][0]["target"]
    notes = []
    p, _ = parse_plan(json.dumps(bad), notes)
    assert p["scene"]["backdrop"] == "" and p["checks"][0]["target"] == 10, p
    assert notes == ["plan.checks[0].target: default", "plan.scene.backdrop: default"], notes
    bad = json.loads(good)
    bad["knowledge"] = [{"who": "npc:x", "learns": "the vault code", "class": "secret-ish", "channel": "overheard"}]
    assert parse_plan(json.dumps(bad))[0]["knowledge"][0]["class"] == "gm-secret", "unreadable class -> the safe side"
    bad["checks"] = bad["checks"][0]
    assert isinstance(parse_plan(json.dumps(bad))[0]["checks"], list), "a single object where an array belongs"
    bad = json.loads(good)
    bad["checks"][0]["target"] = "inf"
    assert parse_plan(json.dumps(bad))[0]["checks"][0]["target"] == 10, "inf: default, no crash"
    p, _ = parse_plan('{"mode": "PLAY"}')
    assert p["firewall"] == "ok" and p["checks"] == [] and p["scene"]["changed"] is False, "a bare plan is filled"
    assert parse_plan(json.dumps(dict(v["plan"], extra=1)))[0] is not None, "extra keys tolerated"
    for case in v["parse"]:
        p, err = parse_plan(case["text"])
        assert (p is not None) == case["ok"] and err.startswith(case["err"]), (case, err)

    # repair prompt
    rp = repair_prompt("x" * 5000, "plan.mode: missing")
    assert "(plan.mode: missing)" in rp and rp.endswith("x" * 2000) and "x" * 2001 not in rp

    # prompts per role
    plan = v["plan"]
    outs = roll_checks(plan, 42)
    for role in ("plan", "narrate", "bookkeep"):
        msgs = build_messages(role, "RULES {player} BODY", player="I pick the lock.", memory="=== MEMORY ===",
                              plan=plan, outcomes=outs, scene="The lock clicks.")
        sys_, user = msgs[0]["content"], msgs[1]["content"]
        assert [m["role"] for m in msgs] == ["system", "user"]
        assert "RULES {player} BODY" in sys_, "rules text is not re-scanned"
        assert "I pick the lock." in user and "=== MEMORY ===" in user
        assert sys_.count("{player}") == 1 and "{player}" not in user, "only the rules' own literal stays"
        assert msgs == build_messages(role, "RULES {player} BODY", player="I pick the lock.",
                                      memory="=== MEMORY ===", plan=plan, outcomes=outs, scene="The lock clicks.")
    p_sys = build_messages("plan", "R")[0]["content"]
    assert _dumps(SCHEMA) in p_sys
    n_sys, n_user = (m["content"] for m in build_messages("narrate", "R", plan=plan, outcomes=outs))
    assert "FULL CREATIVE BUDGET" in n_sys and "NEVER about the story" in n_sys and "FORMATTING" in n_sys
    assert dice_line(outs[0]) in n_user and _dumps(plan) in n_user
    b_sys, b_user = (m["content"] for m in build_messages("bookkeep", "R", scene="The lock clicks."))
    assert "@@SAVE" in b_sys and "@@END" in b_sys and "The lock clicks." in b_user
    assert P["no_rolls"] in b_user
    # the RNG note: BOOKKEEP saves the cursor the app advanced; one formatting source (the WRAPPER paragraph)
    assert drawn(outs) == 2 * len(outs) + sum(2 for o in outs if o["opposed_by"])
    note = rng_note(4, outs)
    assert f"was 4;" in note and f"rng_cursor {4 + drawn(outs)} in STATE.md" in note
    assert note in build_messages("bookkeep", "R", rng=note)[1]["content"]
    assert note not in build_messages("narrate", "R", rng=note)[1]["content"]
    assert "[roll 9 — success]" in P["formatting"] and P["formatting"] in n_sys
    assert v["prompt_sha"] == {r: __import__("hashlib").sha256("\n".join(
        m["content"] for m in build_messages(r, "R", player="go", memory="M", plan=plan, outcomes=outs, scene="S",
                                             rng=rng_note(4, outs))
    ).encode()).hexdigest() for r in ("plan", "narrate", "bookkeep")}, "prompt bytes = Rust twin"

    # role map: every part exists in the pack's stage map; who-knows-what (s0) in all three roles
    for role in ("plan", "narrate", "bookkeep"):
        assert set(parts(role)) == set(P["roles"][role]["why"]), role
        assert "s0" in parts(role) and "begin" in parts(role)
    assert sorted({p for r in P["roles"].values() for p in r["parts"]}) == ["begin"] + [f"s{i}" for i in range(10)]
    try:
        from ..pack import skillpack
        pack = skillpack.load()
    except Exception:
        pack = {}
    for key in ("stages", "reduced"):
        if pack:
            assert all(p in pack[key] for r in P["roles"].values() for p in r["parts"]), key

    # structured output payloads
    assert schema_for("ollama") is SCHEMA and schema_for("anthropic") is None
    once = schema_once(build_messages("plan", "R"), SCHEMA)
    assert _dumps(SCHEMA) not in once[0]["content"] and P["schema_attached"] in once[0]["content"]
    rf = schema_for("openai")
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True

    def strict_ok(s):  # OpenAI strict: every object closed + all properties required
        if s["type"] == "object":
            return (s.get("additionalProperties") is False and set(s["required"]) == set(s["properties"])
                    and all(strict_ok(x) for x in s["properties"].values()))
        return strict_ok(s["items"]) if s["type"] == "array" else True
    assert strict_ok(SCHEMA)
    print("pipeline: ok")


if __name__ == "__main__":
    check()
