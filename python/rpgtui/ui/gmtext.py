"""GM reply renderer: the Markdown the GM writes -> styled terminal text (no raw markup).

Spec (the Rust twin rust/src/ui/richtext.rs follows it exactly):
  blocks   # / ## / ### heading (accent bold; h1/h2 get a ━ rule), > quote (▌ italic muted),
           - * + bullets (•), 1. numbered, --- *** ___ rule, ``` fenced code (muted),
           dice line -> 🎲 badge (total + outcome only), blank line = paragraph gap.
           Single newlines are kept as line breaks (GM prose is written line by line).
  inline   **b** __b__  *i* _i_  <u>u</u>  ~~s~~  `code`  \\-escapes. Openers need a
           non-space after them, closers a non-space before (so "5 * 3" stays literal).
           An opener with no closer styles to the end of its block — so a half-streamed
           "**bol" already shows bold instead of raw asterisks.
  highlight “dialogue” / "dialogue" -> lb-dialogue (text pulled 45% toward the accent); SFX = ALL-CAPS word (3+ letters)
           ending in ! or inside emphasis -> bold accent.
  speaker  `**Name**[:] “…”`, `Name: “…”`, `NAME — “…”` (Name = 1-3 capitalised words, <= 24 chars, the rest
           opens with a quote) -> 2-cell chip in hud.name_colour(Name), bold coloured name, muted separator.

`render(md) -> rich.text.Text` uses the current theme palette (theme.CURRENT).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from rich.text import Text

from . import hud, theme

RULE_W = 40

# ------------------------------------------------------------------ dice lines
_DICE_LINE = re.compile(r"^\s*[\[(]?\s*(?:🎲\s*)?(?:roll|rolls|dice|check)\b|^\s*[\[(]?\s*🎲|\b\d*d\d+\b.*[=→]", re.I)
_OUTCOMES = ["critical success", "critical failure", "strong hit", "weak hit", "partial success",
             "mixed success", "success", "partial", "mixed", "failure", "fail", "miss", "hit"]


def dice(line: str) -> tuple[str, str] | None:
    """(total, OUTCOME) for a roll line, else None. Never returns the formula/modifiers."""
    low = line.lower()
    math = "2d6" in low and "capability" in low and "situational" in low and "total" in low   # test 1c: DICE math copied
    if not (_DICE_LINE.search(line) or math):
        return None
    outcome = next((o for o in _OUTCOMES if re.search(rf"\b{o}\b", low)), "")
    framed = re.match(r"^\s*(?:[\[(]|🎲)", line) is not None
    if not (outcome or framed or re.search(r"\b\d*d\d+\b", low)):
        return None                              # "Roll call: 3 soldiers" is prose, not a roll
    m = re.findall(r"(?:=|→|->|:|roll(?:ed)?|total)\s*\**\s*(\d+)", line, re.I) or re.findall(r"\b(\d+)\b(?!d)", line)
    if not m:
        return None
    return m[-1], outcome.upper()


def referee(line: str) -> str | None:
    """'*Referee: harm capped at 0.*' -> 'harm capped at 0.' (shown as a small badge, like the dice), else None.
    Twin: rust richtext::referee."""
    s = line.strip().strip("*_").strip()
    return s[8:].strip() if s.lower().startswith("referee:") and s[8:].strip() else None


# ------------------------------------------------------------------ inline
@dataclass
class Seg:
    text: str
    b: bool = False
    i: bool = False
    u: bool = False
    s: bool = False
    code: bool = False


_MARKS = [("**", "b"), ("__", "b"), ("~~", "s"), ("*", "i"), ("_", "i")]


def inline(src: str) -> list[Seg]:
    """Parse one block's inline markup into styled segments."""
    out: list[Seg] = []
    st = {"b": False, "i": False, "u": False, "s": False}
    buf = []
    opener: dict[str, str] = {}   # flag -> marker that opened it

    def flush():
        if buf:
            out.append(Seg("".join(buf), **st))
            buf.clear()

    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == "\\" and i + 1 < n and src[i + 1] in "*_`~<\\[]#>-":
            buf.append(src[i + 1]); i += 2; continue
        if c == "`":
            j = src.find("`", i + 1)
            if j > i:
                flush(); out.append(Seg(src[i + 1:j], code=True)); i = j + 1; continue
        if src[i:i + 3].lower() == "<u>":
            flush(); st["u"] = True; i += 3; continue
        if src[i:i + 4].lower() == "</u>":
            flush(); st["u"] = False; i += 4; continue
        hit = next(((m, f) for m, f in _MARKS if src.startswith(m, i)), None)
        if hit:
            m, f = hit
            prev = src[i - 1] if i else " "
            nxt = src[i + len(m)] if i + len(m) < n else " "
            if m.startswith("_") and prev.isalnum() and nxt.isalnum():
                hit = None                       # snake_case / mid-word underscore stays literal
            elif st[f] and opener.get(f) == m and not prev.isspace():
                flush(); st[f] = False; opener.pop(f, None); i += len(m); continue
            elif not st[f] and not nxt.isspace():
                flush(); st[f] = True; opener[f] = m; i += len(m); continue
        buf.append(c)
        i += 1
    flush()
    return out


# ------------------------------------------------------------------ highlights
_SFX = re.compile(r"\b[A-Z][A-Z'\-]{2,}(?:!+|\?!|…)?")


def _style(seg: Seg, extra: str = "") -> str:
    p = theme.CURRENT or theme.variables(None)
    parts = [extra] if extra else []
    if seg.code:
        return f"{p['lb-muted']} on {p['lb-panel-hi']}"
    if seg.b: parts.append("bold")
    if seg.i: parts.append("italic")
    if seg.u: parts.append("underline")
    if seg.s: parts.append("strike")
    return " ".join(parts)


def _emit(t: Text, segs: list[Seg], quote: list[bool], base: str = "") -> None:
    p = theme.CURRENT or theme.variables(None)
    for seg in segs:
        if seg.code:
            t.append(seg.text, _style(seg)); continue
        pos = 0
        for m in _SFX.finditer(seg.text):
            word = m.group(0)
            if not (word.endswith("!") or seg.b or seg.i):
                continue
            _plain(t, seg, seg.text[pos:m.start()], quote, base)
            t.append(word, f"bold {p['lb-accent']}" + (" underline" if seg.u else ""))
            pos = m.end()
        _plain(t, seg, seg.text[pos:], quote, base)


def _plain(t: Text, seg: Seg, s: str, quote: list[bool], base: str) -> None:
    """Append text, colouring spans inside quotes as dialogue (quote state carries across segs)."""
    run = []

    def put():
        if run:
            t.append("".join(run), _style(seg, (theme.CURRENT or theme.variables(None))["lb-dialogue"] if quote[0] else base))
            run.clear()
    for ch in s:
        if ch in "“\"" and not quote[0]:
            put(); quote[0] = True; run.append(ch)
        elif ch in "”\"" and quote[0]:
            run.append(ch); put(); quote[0] = False
        else:
            run.append(ch)
    put()


# ------------------------------------------------------------------ blocks
_HEAD = re.compile(r"^(#{1,6})\s+(.*)$")
_RULE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
_BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_NUM = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")
_WORD = r"[A-Z][\w'’.-]*"
_SPEAKER = [
    re.compile(rf"^\*\*({_WORD}(?: {_WORD}){{0,2}}?):?\*\*(:?\s*)(.*)$"),
    re.compile(rf"^({_WORD}(?: {_WORD}){{0,2}})(:\s*)(.*)$"),
    re.compile(r"^([A-Z][A-Z'’.-]+(?: [A-Z][A-Z'’.-]+){0,2})(\s+[—–]\s*)(.*)$"),
]


def speaker(line: str) -> tuple[str, str, str] | None:
    """(name, separator, rest) when the line is dialogue from a named speaker, else None."""
    for rx in _SPEAKER:
        m = rx.match(line.strip())
        if m and len(m.group(1)) <= 24 and re.match(r"[*_\s]*[“\"‘'«]", m.group(3)):
            return m.group(1), m.group(2), m.group(3)
    return None


# the engine's commit receipt ("committed T0004; updated STATE, WORLD…") is bookkeeping, never the player's
# to see; some models print it anyway. Twin: rust richtext::is_receipt.
RECEIPT = re.compile(r"^\W*(committed\s+T\d+|turn\s+T?\d+\s+(locked|committed|saved)\b|T\d{3,}\]?\s*[—–-]|panel\s+\d+\b)", re.I)   # full: comic "Panel 5:" headings

# GM process talk is never story (pack-start leak, test 2026-12-02 B2): a phase name ("Phase P5 — Pack Start", "P6
# re-init"), "Next step:", a campaign file name ("I'll write the fresh STATE.md"), a sheet op ("sk:cloudstep-sword (owned)").
# Twin: richtext::is_process (same words, same boundaries).
PROCESS = re.compile(
    r"^\W*(?:phase\s+p\d+\b|next\s+step\s*:|p\d+\s+re[-‑–—]?init\b)"
    r"|\b(?:STATE|KNOWLEDGE|RELATIONSHIPS|THREADS|CHARACTER|FORMER_HERO|WORLD|NPCS|GM_SECRET|CAMPAIGN|PACK|TURNS|JOURNAL"
    r"|DICE|INDEX|START-HERE|COMMANDS)\.md\b"
    r"|\b(?:sk|ab|sp|npc|item):[\w@‑'-]+\s*\((?:owned|available|locked)\b", re.I)


def process(line: str) -> bool:
    return PROCESS.search(line) is not None


def render(md: str) -> Text:
    p = theme.CURRENT or theme.variables(None)
    t = Text()
    fence = False
    blank = False
    for raw in md.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if line.strip().startswith("```"):
            fence = not fence
            continue
        if fence:
            t.append("  " + line + "\n", f"{p['lb-muted']}")
            continue
        if RECEIPT.match(line) or process(line):
            continue
        if not line.strip():
            if not blank and t.plain:
                t.append("\n")
            blank = True
            continue
        blank = False
        quote = [False]
        if (h := _HEAD.match(line)):
            level, body = len(h.group(1)), h.group(2).strip("# ").strip()
            for seg in inline(body):
                seg.b = True
                t.append(seg.text.upper() if level == 1 else seg.text, f"bold {p['lb-accent']}" + (" italic" if seg.i else "") + (" underline" if seg.u else ""))
            t.append("\n")
            if level <= 2:
                t.append("━" * RULE_W + "\n", p["lb-accent-dim"])
            continue
        if _RULE.match(line):
            t.append("─" * RULE_W + "\n", p["lb-frame"])
            continue
        if (rf := referee(line)) is not None:   # test 1b: the referee's note is a small badge, not a story line
            t.append(" REFEREE ", f"bold {p['lb-bg']} on {p['lb-accent-dim']}")
            t.append(f" {rf} ", f"{p['lb-muted']} on {p['lb-panel-hi']}")
            t.append("\n")
            continue
        if (d := dice(line)):
            total, outcome = d
            t.append(" 🎲 ", f"{p['lb-bg']} on {p['lb-accent']}")
            t.append(f" {total} ", f"bold {p['lb-accent']} on {p['lb-panel-hi']}")
            if outcome:
                t.append(f" {outcome} ", f"bold {p['lb-text']} on {p['lb-panel-hi']}")
            t.append("\n")
            continue
        if line.lstrip().startswith(">"):
            body = line.lstrip()[1:].lstrip()
            t.append("▌ ", p["lb-accent-dim"])
            segs = inline(body)
            for s_ in segs:
                s_.i = True
            _emit(t, segs, quote, p["lb-muted"])
            t.append("\n")
            continue
        if (b := _BULLET.match(line)):
            t.append(b.group(1) + "• ", p["lb-accent"])
            _emit(t, inline(b.group(2)), quote)
            t.append("\n")
            continue
        if (nm := _NUM.match(line)):
            t.append(f"{nm.group(1)}{nm.group(2)}. ", p["lb-accent"])
            _emit(t, inline(nm.group(3)), quote)
            t.append("\n")
            continue
        if (sp := speaker(line)):
            name, sep, line = sp
            col = hud.name_colour(name)
            t.append("  ", f"on {col}")
            t.append(" " + name, f"bold {col}")
            t.append(sep.rstrip() + " ", p["lb-muted"])
        _emit(t, inline(line), quote)
        t.append("\n")
    t.rstrip()
    return t


# ------------------------------------------------------------------ self-check
def _spans(t: Text) -> list[tuple[str, str]]:
    return [(t.plain[s.start:s.end], str(s.style)) for s in t.spans]


def demo() -> None:
    theme.variables("wuxia")
    a = theme.CURRENT["lb-accent"]
    t = render("The rain **hammers** the roof and *she* <u>swears</u> an oath.")
    assert "**" not in t.plain and "<u>" not in t.plain and "*" not in t.plain
    sp = dict(_spans(t))
    assert "bold" in sp["hammers"] and "italic" in sp["she"] and "underline" in sp["swears"]
    # streaming: half-written bold already renders bold, no raw asterisks
    t = render("He draws his **blad")
    assert t.plain == "He draws his blad" and "bold" in dict(_spans(t))["blad"]
    # literal asterisk with spaces, snake_case
    assert render("5 * 3 = 15 and file_name").plain == "5 * 3 = 15 and file_name"
    # dialogue + SFX
    t = render('“Run!” she shouts. BOOM! The wall caves in. *CRACK*')
    sp = _spans(t)
    assert any(txt.startswith("“Run!”") and theme.CURRENT["lb-dialogue"] in sty for txt, sty in sp)
    assert ("BOOM!", f"bold {a}") in sp and any(txt == "CRACK" and a in sty for txt, sty in sp)
    assert not any(txt == "The" and a in sty for txt, sty in sp)        # normal caps word untouched
    # headings, lists, quotes, rules
    t = render("## The Sunken Archive\n- a lantern\n1. first\n> an old voice\n---\nend")
    assert "The Sunken Archive\n" + "━" * RULE_W in t.plain
    assert "• a lantern" in t.plain and "1. first" in t.plain and "▌ an old voice" in t.plain and "─" * RULE_W in t.plain
    # dice: result only
    assert dice("[roll 9 — success]") == ("9", "SUCCESS")
    assert dice("Roll: 2d6+1 = 9 → partial success") == ("9", "PARTIAL SUCCESS")
    assert dice("She smiles.") is None and dice("He has 2 swords.") is None
    assert dice("Roll call: 3 soldiers stand.") is None and dice("Check the door twice.") is None
    t = render("[roll 2d6+1 = 11 — critical success]")
    assert "2d6" not in t.plain and "11" in t.plain and "CRITICAL SUCCESS" in t.plain
    # test 1c: the DICE math line a model copied shows as the badge only (rust richtext twin)
    t = render("@protagonist: sneak — 2d6 4+1, capability 6, situational +1, total 12 vs T11, margin +1, full success.")
    assert "capability" not in t.plain and "12" in t.plain and "SUCCESS" in t.plain, t.plain
    t = render("[roll 10 — partial success] @protagonist: haggle — 2d6 1+5, capability 3, situational +1, total 10 vs "
               "npc:fat-bao 11 (2d6 3+2, capability 4, situational +2), margin -1, partial success.")
    assert "capability" not in t.plain and " 10 " in t.plain and "PARTIAL SUCCESS" in t.plain, t.plain
    # the referee's note: a badge, not an italic story line
    assert referee("*Referee: harm capped at 0.*") == "harm capped at 0." and referee("The referee: nods.") is None
    assert render("*Referee: fatigue +1.*").plain.rstrip() == " REFEREE  fatigue +1."
    # paragraph spacing: one gap however many blank lines; single newlines kept
    assert render("a\n\n\n\nb\nc").plain == "a\n\nb\nc"
    # speaker chips
    assert speaker('**Hale:** “You were at the docks.”') [::2] == ("Hale", "“You were at the docks.”")
    assert speaker('Doyle: "Lots of people were."')[0] == "Doyle"
    assert speaker("HALE — “Smoke.”") == ("HALE", " — ", "“Smoke.”")
    assert speaker("**Status:** wounded") is None and speaker("Note: the door is locked.") is None
    t = render('Doyle: "Lots of people were."')
    assert t.plain == '   Doyle: "Lots of people were."', t.plain
    assert any(sp.start == 0 and str(sp.style) == f"on {hud.name_colour('Doyle')}" for sp in t.spans)
    assert render("HALE — “Smoke.”").plain == "   HALE — “Smoke.”"
    # the commit receipt is hidden; prose that merely says "committed" is not (rust richtext test has the same)
    r = render("Ticks.\n\ncommitted T0004; updated STATE, WORLD; save_revision 4\n*committed T0001*\nHe committed to it.\n"
               "(Turn 0002 locked. World state advancing.)\n[T0002] — Ren confronts the footman.\nTurn 3 begins at dusk.")
    assert r.plain == "Ticks.\n\nHe committed to it.\nTurn 3 begins at dusk.", r.plain
    # GM process talk (phase names, file names, sheet ops, next steps) is never story: hidden, the prose stays
    r = render("Phase P5 — Pack Start (hero synthesis & lock)\n**Next step:** P6 re-init.\nI'll write the fresh STATE.md now.\n"
               "  • sk:cloudstep-sword (owned) – your signature.\n  • ab:qi-sense@2 (available – prereqs met) – deepen.\n"
               "Ren bows to the magistrate.\nThe phase of the moon is full.")
    assert r.plain == "Ren bows to the magistrate.\nThe phase of the moon is full.", r.plain
    print("gmtext ok")


if __name__ == "__main__":
    demo()
