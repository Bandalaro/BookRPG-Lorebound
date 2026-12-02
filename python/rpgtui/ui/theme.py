"""16-bit look shared by every screen: warm dark base (matches the BookRPG site), chunky
double-line window frames like an SNES RPG menu, and an accent taken from the current
world's own sprite palette — so each genre tints the whole UI.

Screens use Textual CSS variables: $lb-accent, $lb-accent-dim, $lb-panel, $lb-frame, …
set once per app via `variables(world)`.
"""
from __future__ import annotations

import colorsys
import json
import re
from pathlib import Path

SCENES = Path(__file__).resolve().parent.parent / "scenes"

BASE = {                      # LPC warm wood/brass/parchment ramps (lpc-ui.md)
    "lb-bg": "#120c08",       # page
    "lb-panel": "#1e140d",    # window fill (dark wood)
    "lb-panel-hi": "#2e1e12",  # selected row / hover
    "lb-frame": "#6b4628",    # mid wood: plain borders, scrollbars
    "lb-frame-hi": "#c48a4c",  # bevel light edge (top + left), light from the upper left
    "lb-frame-lo": "#3d2615",  # bevel shadow edge (bottom + right)
    "lb-text": "#f3e6cf",     # parchment
    "lb-muted": "#b39a7c",
    "lb-good": "#8fd18a",
    "lb-bad": "#e86a5a",
}
DEFAULT_ACCENT = "#ffb347"     # BookRPG amber


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c))) for c in rgb)


def accent_for(world: str | None) -> str:
    """Most vivid bright colour in the world's sprite palette (fallback: BookRPG amber)."""
    try:
        pal = json.loads((SCENES / f"{world}.json").read_text(encoding="utf-8"))["palette"]
    except (OSError, KeyError, ValueError, TypeError):
        return DEFAULT_ACCENT
    best, score = DEFAULT_ACCENT, 0.0
    for h in pal:
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
        _, s, v = colorsys.rgb_to_hsv(r, g, b)
        if v >= .55 and s * v > score:
            best, score = h, s * v
    return best


def variables(world: str | None) -> dict[str, str]:
    a = accent_for(world)
    r, g, b = (int(a[i:i + 2], 16) for i in (1, 3, 5))
    tr, tg, tb = (int(BASE["lb-text"][i:i + 2], 16) for i in (1, 3, 5))
    v = {**BASE, "lb-accent": a, "lb-accent-dim": _hex((r * .45, g * .45, b * .45)),
         "lb-accent-lo": _hex((r * .28, g * .28, b * .28)),   # focused bevel's shadow edge
         # spoken lines: text pulled 45% toward the world's accent — distinct, still warm
         "lb-dialogue": _hex((tr + (r - tr) * .45, tg + (g - tg) * .45, tb + (b - tb) * .45))}
    CURRENT.clear()
    CURRENT.update(v)
    return v


CURRENT: dict[str, str] = {}   # palette in use; lets rich Text styles say "$lb-accent" too


def s(style: str) -> str:
    """Resolve $lb-* tokens in a rich style string against the current palette."""
    if not CURRENT:
        variables(None)
    return re.sub(r"\$(lb-[\w-]+)", lambda m: CURRENT.get(m.group(1), ""), style)


# Shared widget styling — every screen gets the same 16-bit window language.
CSS = """
Screen {
    background: $lb-bg; color: $lb-text;
    scrollbar-background: $lb-bg; scrollbar-background-hover: $lb-bg; scrollbar-background-active: $lb-bg;
    scrollbar-color: $lb-frame; scrollbar-color-hover: $lb-accent-dim; scrollbar-color-active: $lb-accent;
    scrollbar-corner-color: $lb-bg;
}
* { scrollbar-background: $lb-bg; scrollbar-color: $lb-frame; scrollbar-color-hover: $lb-accent-dim; scrollbar-color-active: $lb-accent; }
.window {
    background: $lb-panel; border-title-color: $lb-accent;
    border-top: outer $lb-frame-hi; border-left: outer $lb-frame-hi;
    border-bottom: outer $lb-frame-lo; border-right: outer $lb-frame-lo;
    border-title-style: bold; border-subtitle-color: $lb-muted; padding: 0 1;
}
.window:focus-within {
    border-top: outer $lb-accent; border-left: outer $lb-accent;
    border-bottom: outer $lb-accent-lo; border-right: outer $lb-accent-lo;
}
.hint { color: $lb-muted; height: 1; }
.label { color: $lb-accent; text-style: bold; margin-top: 1; }
Input {
    background: $lb-bg; color: $lb-text; padding: 0 1;
    border-top: tall $lb-frame-lo; border-left: tall $lb-frame-lo;
    border-bottom: tall $lb-frame-hi; border-right: tall $lb-frame-hi;
}
Input:focus { border: tall $lb-accent; }
Input > .input--placeholder { color: $lb-frame; }
Button {
    background: $lb-panel-hi; color: $lb-text; min-width: 12; text-style: bold;
    border-top: tall $lb-frame-hi; border-left: tall $lb-frame-hi;
    border-bottom: tall $lb-frame-lo; border-right: tall $lb-frame-lo;
}
Button:hover { background: $lb-frame; }
Button:focus {
    color: $lb-accent; border-top: tall $lb-accent; border-left: tall $lb-accent;
    border-bottom: tall $lb-accent-lo; border-right: tall $lb-accent-lo;
}
Button.-primary { background: $lb-accent; color: $lb-bg; border: tall $lb-accent; }
Button.-primary:focus { border: tall $lb-text; color: $lb-bg; }
RadioSet, ListView, OptionList {     /* sunken wells: shadow on top, light below */
    background: $lb-bg; border-top: tall $lb-frame-lo; border-left: tall $lb-frame-lo;
    border-bottom: tall $lb-frame-hi; border-right: tall $lb-frame-hi;
}
RadioSet:focus, ListView:focus, OptionList:focus { border: tall $lb-accent; }
RadioButton { background: transparent; }
RadioButton > .toggle--button { background: $lb-panel-hi; color: $lb-frame; }
RadioButton.-on > .toggle--button { color: $lb-accent; }
RadioButton > .toggle--label { background: transparent; }
RadioSet:focus > RadioButton.-selected > .toggle--label { background: $lb-panel-hi; color: $lb-accent; }
RadioButton.-selected, ListItem.-highlight, OptionList > .option-list--option-highlighted {
    background: $lb-panel-hi; color: $lb-accent;
}
ListView > ListItem.-highlight { background: $lb-panel-hi; }
Select > SelectCurrent {
    background: $lb-bg; border-top: tall $lb-frame-lo; border-left: tall $lb-frame-lo;
    border-bottom: tall $lb-frame-hi; border-right: tall $lb-frame-hi;
}
Select:focus > SelectCurrent { border: tall $lb-accent; }
Footer { background: $lb-panel; color: $lb-muted; }
Footer .footer-key--key { background: $lb-accent; color: $lb-bg; }
"""


def demo() -> None:
    for w in [p.stem for p in SCENES.glob("*.json")]:
        a = accent_for(w)
        assert a.startswith("#") and len(a) == 7, (w, a)
    assert accent_for("no-such-world") == DEFAULT_ACCENT
    v = variables("wuxia")
    assert v["lb-accent"] != DEFAULT_ACCENT and v["lb-bg"] == BASE["lb-bg"]
    lum = lambda h: sum(int(h[i:i + 2], 16) for i in (1, 3, 5))
    assert lum(BASE["lb-frame-hi"]) > lum(BASE["lb-frame"]) > lum(BASE["lb-frame-lo"]) > lum(BASE["lb-panel"])
    assert lum(v["lb-accent"]) > lum(v["lb-accent-lo"])
    print("theme ok —", {w.stem: accent_for(w.stem) for w in SCENES.glob("*.json")})


if __name__ == "__main__":
    demo()
