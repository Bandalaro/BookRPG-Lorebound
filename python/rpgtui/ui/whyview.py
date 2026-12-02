"""WHY view — "why did the GM say that?" (docs/features/recall-why-view.md, roadmap Phase 1b). Twin: rust/src/ui/whyview.rs.

For one turn it shows what the GM was handed: the recalled MEMORY facts (each with its source turn, class and
holder) and, per NPC agent in the scene, that NPC's own KNOWLEDGE rows. Nothing here calls a model.

record() is the one per-turn store helper: the orchestrator calls it once per crew turn, before Records commits
(the index still matches what the agents were given). It recomputes the same class-filtered recall memory.facts()
used (same query, same caps) and keeps the NPC rows exactly as crew.npc_inputs gave them, then stores the set as one
JSON row in game.db `why` (created here on first use; not in DUMP_TABLES, so store dumps are unchanged).
Display filter: an NPC's gm-secret / actor-known rows are never shown (counted as "private"): the NPC knew them,
the player must not read them.

Check: python -m rpgtui.ui.whyview  (vectors data/whyview_vectors.json, shared with the Rust #[test])
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Static

from ..memory import ftsindex, memory
from . import hud, pointer, theme
from ..art import looks
from ..core.engine_native import FACT, HOLDER, KLASS
from ..memory.graph import KNOWN_CLASS
from ..social.situation import name_of
from ..core.records import _cells
from ..core.store import P, is_save

VECTORS = looks.DATA / "whyview_vectors.json"
SHOWN = ftsindex.DEFAULT_ALLOWED          # classes the player may read (an NPC's other rows stay hidden)
TABLE = "CREATE TABLE IF NOT EXISTS why (turn INTEGER PRIMARY KEY, record TEXT NOT NULL)"


# ---------------------------------------------------------------- data (pure; parity with whyview.rs)

def _num(s) -> int:
    m = re.search(r"\d+", str(s or ""))
    return int(m.group(0)) if m else 0


def _text(s: str) -> str:
    t = " ".join(str(s).split())
    return t[:memory.FACT_MAX] + "…" if len(t) > memory.FACT_MAX else t


def recalled(known: list[dict]) -> list[dict]:
    """recall's `known` -> the facts memory.facts put in the MEMORY block (same order, dedupe and caps)."""
    out, seen = [], set()
    for k in known:
        t = _text(k["fact"])
        if not t or t in seen:
            continue
        seen.add(t)
        out.append({"turn": int(k.get("turn") or 0), "class": k.get("class") or "", "holder": k.get("holder") or "",
                    "fact": t})
        if len(out) == memory.MEM_MAX:
            break
    return out


def knows_rows(knows: str) -> list[dict]:
    """crew.npc_inputs `knows` (its KNOWLEDGE table heads + that NPC's rows) -> [{turn, class, fact}]."""
    out, head = [], []
    for ln in knows.split("\n"):
        if not ln.strip().startswith("|"):
            continue
        c = _cells(ln)
        low = [x.lower() for x in c]
        if any(x in HOLDER for x in low):
            head = low
            continue
        if not head:
            continue
        d = dict(zip(head, c))
        fact = next((d[n] for n in FACT if d.get(n)), "") or " · ".join(
            v for h, v in zip(head, c) if v and h not in HOLDER)
        cls = next((d[n] for n in KLASS if d.get(n)), "").lower()
        out.append({"turn": _num(d.get("turn")), "class": cls if cls in KNOWN_CLASS else "gm-secret",
                    "fact": _text(fact)})
    return out


def build(turn: int, player: str, recall: bool, known: list[dict], npcs: list[dict], scenes=()) -> dict:
    """The stored recall set of one turn. npcs = crew.npc_inputs dicts (id, name, knows). scenes = memory.scenes."""
    return {"turn": int(turn), "player": player.strip(), "recall": bool(recall), "facts": recalled(known),
            "scenes": [{"turn": int(x["turn"]), "text": x["text"]} for x in scenes],
            "npcs": [{"id": n["id"], "name": n["name"], "knows": knows_rows(n.get("knows", ""))} for n in npcs]}


def dumps(rec: dict) -> str:
    return json.dumps(rec, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _tn(n: int) -> str:
    return f"T{n:04d}" if n > 0 else "T----"


def lines(rec: dict | None) -> list[list[str]]:
    """[kind, text] rows of the view. kind: h heading, n NPC name, t text, m muted, "" blank."""
    if not rec:
        return [["m", "No recall was recorded for this turn. Crew turns record it from now on."]]
    out = [["h", f"TURN {_tn(rec['turn'])}"], ["m", f"You: {rec['player']}"], ["", ""]]
    facts = rec["facts"]
    out.append(["h", f"WHAT THE GM WAS GIVEN · {len(facts)} fact{'s' * (len(facts) != 1)}"])
    if not rec["recall"]:
        out.append(["m", "Memory recall was off for this turn (Settings)."])
    elif not facts and not rec.get("scenes"):
        out.append(["m", "Nothing matched in the save: the GM worked from the scene and the save files."])
    for f in facts:
        who = f" · {name_of(f['holder'])}" if f["holder"] else ""
        out.append(["t", f"{_tn(f['turn'])} · {f['class'] or 'unclassed'}{who} · {f['fact']}"])
    for x in rec.get("scenes", []):   # records before the scene snippets have none
        out.append(["t", f"{_tn(x['turn'])} · scene · {x['text']}"])
    out += [["", ""], ["h", f"WHAT EACH NPC KNEW · {len(rec['npcs'])} in the scene"]]
    if not rec["npcs"]:
        out.append(["m", "No NPC agent ran this turn (nobody with a card in the scene, or a small crew)."])
    for n in rec["npcs"]:
        out.append(["n", n["name"] or name_of(n["id"])])   # names only: ids stay in the save
        shown = [k for k in n["knows"] if k["class"] in SHOWN]
        for k in shown:
            out.append(["t", f"  {_tn(k['turn'])} · {k['class']} · {k['fact']}"])
        hid = len(n["knows"]) - len(shown)
        if hid:
            out.append(["m", f"  + {hid} private (what only they know stays hidden)"])
        if not n["knows"]:
            out.append(["m", "  (nothing recorded)"])
    return out


# ---------------------------------------------------------------- store (game.db `why`)

def record(root, turn: int, player: str, npcs: list[dict], recall: bool = True) -> dict | None:
    """Per-turn store helper (call once per crew turn, after the cast's npc_inputs, before Records). Never raises:
    a failure only costs this turn's WHY page."""
    try:
        root = P(root)
        known, sc = [], []
        if recall and (root / "STATE.md").is_file():
            h = hud.read(root)
            if memory.build_query(player, h["present"], h["position"]):   # the Director's MEMORY: FILES "files"
                known, sc = memory.gather(root, player, h["present"], h["position"],
                                          files=memory.files_section(root, h["present"]))
        rec = build(turn, player, recall, known, npcs, sc)
        if is_save(root):
            with root.save.tx():
                root.save.con.execute(TABLE)
                root.save.con.execute("INSERT OR REPLACE INTO why(turn, record) VALUES (?, ?)", (rec["turn"], dumps(rec)))
        return rec
    except Exception as e:  # noqa: BLE001 — the WHY page is an extra, never a blocker
        memory._debug(f"whyview: not recorded ({type(e).__name__}: {e})")
        return None


def turns(root) -> list[int]:
    """Recorded turns, oldest first."""
    root = P(root)
    if not is_save(root):
        return []
    with root.save.lock:
        root.save.con.execute(TABLE)
        return [r[0] for r in root.save.con.execute("SELECT turn FROM why ORDER BY turn")]


def load(root, turn: int) -> dict | None:
    root = P(root)
    if not is_save(root):
        return None
    with root.save.lock:
        root.save.con.execute(TABLE)
        r = root.save.con.execute("SELECT record FROM why WHERE turn=?", (turn,)).fetchone()
    return json.loads(r[0]) if r else None


# ---------------------------------------------------------------- the screen

KEYS = (("←→", "turn"), ("↑↓", "scroll"), ("esc", "back"))
STYLE = {"h": "bold $lb-accent", "n": "bold", "t": "", "m": "$lb-muted", "": ""}


def render(rows: list[list[str]]) -> Text:
    t = Text()
    for i, (k, s) in enumerate(rows):
        if i:
            t.append("\n")
        t.append(s, style=theme.s(STYLE[k]) if STYLE[k] else "")
    return t


class WhyScreen(Screen):
    """WHY (key / command chosen by the app). Opens on `turn` (default: the newest recorded turn)."""
    DEFAULT_CSS = """
    .vbanner { height: 1; background: $lb-panel; } .vkeys { height: 1; background: $lb-panel; }
    #wscroll { height: 1fr; }
    """
    BINDINGS = [Binding("escape,w", "back", show=False), Binding("left", "step(-1)", show=False),
                Binding("right", "step(1)", show=False)]

    def __init__(self, game_dir, turn: int | None = None, hero: str = ""):
        super().__init__()
        self.game_dir, self.hero = P(game_dir), hero
        self.turns = turns(self.game_dir)
        self.i = self.turns.index(turn) if turn in self.turns else len(self.turns) - 1

    def compose(self) -> ComposeResult:
        yield Static(id="wbanner", classes="vbanner")
        sc = VerticalScroll(id="wscroll", classes="window")
        sc.border_title = "WHY DID THE GM SAY THAT?"
        with sc:
            yield Static(id="wbody")
        with Horizontal(classes="vkeys"):
            yield Static(pointer.bar_text(KEYS))

    def on_mount(self) -> None:
        self.show()

    def show(self) -> None:
        turn = self.turns[self.i] if self.turns else None
        rec = load(self.game_dir, turn) if turn is not None else None
        b = Text()
        b.append(" ◆ ", style=theme.s("bold $lb-accent"))
        b.append("WHY", style="bold")
        if self.hero:
            b.append(f" ▸ {self.hero}", style=theme.s("$lb-muted"))
        pos = f"{self.i + 1}/{len(self.turns)} " if self.turns else ""
        self.query_one("#wbanner", Static).update(hud.bar_text(b, pos, self.size.width or 80))
        self.query_one("#wbody", Static).update(render(lines(rec)))
        self.query_one("#wscroll").scroll_home(animate=False)

    def action_step(self, d: int) -> None:
        j = max(0, min(len(self.turns) - 1, self.i + d))
        if j != self.i:
            self.i = j
            self.show()

    def action_back(self) -> None:
        self.dismiss(None)


# ---------------------------------------------------------------- check

def _seed(tmp: Path) -> Path:
    g = tmp / "fixture"
    memory.seed(g, json.loads(memory.VECTORS.read_text(encoding="utf-8"))["fixture"])
    return g


def _case(g, c: dict) -> dict:
    from ..social import crew
    inputs = [crew.npc_inputs(g, nid, name) for nid, name in c["npcs"]]
    return record(g, c["turn"], c["player"], inputs, c["recall"])


def check() -> int:
    from ..core import store
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        g = _seed(Path(tmp))
        for c in v["cases"]:
            rec = _case(g, c)
            assert dumps(rec) == c["record"], f"\n--- {c['player']!r}\n got {dumps(rec)}\nwant {c['record']}"
            assert lines(rec) == c["lines"], f"\n--- {c['player']!r}\n got {lines(rec)}\nwant {c['lines']}"
            assert "assassin" not in json.dumps(lines(rec)).lower(), "gm-secret shown"
            if rec["recall"]:   # the facts are exactly the MEMORY block's
                h = hud.read(g)
                got = [f"- {_tn(f['turn'])} · {f['fact']}".replace("T---- ", "") for f in rec["facts"]]
                got += [memory._scene_line(x) for x in rec["scenes"]]
                fr, sc = memory.gather(g, c["player"], h["present"], h["position"],
                                       files=memory.files_section(g, h["present"]))
                assert got == [memory._line(f) for f in fr] + [memory._scene_line(x) for x in sc], got
        assert lines(None) == v["empty"]
        sc = lines(build(9, "x", True, [], [], [{"turn": 30, "text": "The carriage rolled past."}]))
        assert ["t", "T0030 · scene · The carriage rolled past."] in sc and sc[4][0] == "t", sc
        # store round trip: record into game.db, list + load back
        root, _ = store.open_campaign(g)
        c = v["cases"][0]
        _case(root, c)
        _case(root, {**c, "turn": c["turn"] + 1})
        assert turns(root) == [c["turn"], c["turn"] + 1] and dumps(load(root, c["turn"])) == c["record"]
        assert load(root, 1) is None
        root.save.close()
    return len(v["cases"])


def write_vectors(cases: list[dict]) -> None:
    """Regenerate the vectors from case inputs (run by hand when the format changes; then re-run both checks)."""
    with tempfile.TemporaryDirectory() as tmp:
        g = _seed(Path(tmp))
        for c in cases:
            rec = _case(g, c)
            c["record"], c["lines"] = dumps(rec), lines(rec)
    VECTORS.write_text(json.dumps({"cases": cases, "empty": lines(None)}, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8", newline="\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        write_vectors([{k: c[k] for k in ("turn", "player", "npcs", "recall")}
                       for c in json.loads(VECTORS.read_text(encoding="utf-8"))["cases"]])
    print(f"whyview: {check()} vectors ok")
