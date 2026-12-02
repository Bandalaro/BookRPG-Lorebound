"""RPG-TUI — a dedicated terminal RPG player wrapping the rpg-engine skill."""
import os as _os
import sys as _sys

__version__ = "0.1.0"

# display-fixes.md: runs before Textual is imported (its colour constants are read at import).
# NO_COLOR (exported by some shells / agent tools) made Textual add its Monochrome filter: the whole UI went grey,
# and that filter crashed on a style-less segment ("monochrome_style: NoneType has no .color"). A pixel-art game
# ignores it. Windows consoles (Windows Terminal, VS Code, conhost 1703+) all do 24-bit colour, so detection
# (TERM=dumb -> no colour at all) is skipped there; elsewhere only when COLORTERM says so. An explicit
# TEXTUAL_COLOR_SYSTEM still wins.
_os.environ.pop("NO_COLOR", None)
if _sys.platform == "win32" or _os.environ.get("COLORTERM", "").strip().lower() in ("truecolor", "24bit"):
    _os.environ.setdefault("TEXTUAL_COLOR_SYSTEM", "truecolor")
