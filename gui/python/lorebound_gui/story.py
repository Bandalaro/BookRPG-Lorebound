"""GM markdown -> styled runs for the story pane. Inline marks come from the app's own renderer (rpgtui.ui.gmtext.inline,
twin of rust richtext::inline); this file only adds the line kinds and dialogue colour. Twin: gui/rust/src/story.rs.

A run is (text, colour key, bold, italic, underline); colour keys are skin.json "story" entries."""
import re

from rpgtui.ui.gmtext import inline

OPEN, CLOSE, BOTH = "“", "”", '"'
FX_MARK = re.compile(r"\{\{fx:[^}]*\}\}|\{\{[^}\n]*$")   # = rpgtui app._FX_MARK: whole markers + a half-streamed one


def render(md: str) -> list[tuple[str, str, bool, bool, bool]]:
    runs: list[tuple[str, str, bool, bool, bool]] = []
    quote = False
    lines = FX_MARK.sub("", md).split("\n")
    for n, line in enumerate(lines):
        t = line.strip()
        base, b0, i0, lead, body = "text", False, False, "", line
        if t.startswith("```"):
            body = ""
        elif t.startswith("#"):
            base, b0, body = "heading", True, t.lstrip("#").strip()
        elif t.startswith(">"):
            base, i0, body = "quote", True, t[1:].strip()
        elif t in ("---", "***", "___"):
            base, body = "quote", "─" * 24
        elif t[:2] in ("- ", "* ", "+ "):
            lead, body = "• ", t[2:]
        if not t:
            quote = False                     # a blank line ends any open dialogue
        if lead:
            runs.append((lead, base, b0, i0, False))
        for seg in inline(body) if body else []:
            b, i, u = b0 or seg.b, i0 or seg.i, seg.u
            piece = ""
            for ch in seg.text:
                if base == "text" and ch in (OPEN, CLOSE, BOTH):
                    opening = ch == OPEN or (ch == BOTH and not quote)
                    if opening:
                        if piece:
                            runs.append((piece, "text", b, i, u))
                        piece, quote = ch, True
                    else:
                        runs.append((piece + ch, "dialogue", b, i, u))
                        piece, quote = "", False
                else:
                    piece += ch
            if piece:
                runs.append((piece, "dialogue" if quote and base == "text" else base, b, i, u))
        if n < len(lines) - 1:
            runs.append(("\n", "text", False, False, False))
    return runs


def demo() -> None:
    got = render('## Head\n\n"Hi," she said. **Bold** and *it*.\n> quoted\n- item')
    flat = "".join(r[0] for r in got)
    assert flat == 'Head\n\n"Hi," she said. Bold and it.\nquoted\n• item', flat
    assert ('"Hi,"', "dialogue", False, False, False) in got, got
    assert any(r[0] == "Bold" and r[2] for r in got) and any(r[0] == "it" and r[3] for r in got), got
    assert got[0] == ("Head", "heading", True, False, False), got
    flat = "".join(r[0] for r in render("Fire {{fx:fire/burst}}roars.\nHalf {{fx:ic"))
    assert flat == "Fire roars.\nHalf ", flat
    print("story ok")


if __name__ == "__main__":
    demo()
