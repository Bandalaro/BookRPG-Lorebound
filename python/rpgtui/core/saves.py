"""Save-card data for the Load Game screen, read from each campaign's game.db (or its .md folder if not opened yet).
Read-only except `trash()`, which MOVES a campaign to <games>/.trash/ (recoverable),
never deletes it."""
from __future__ import annotations

import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from . import engine_native, store


@dataclass
class SaveInfo:
    slug: str
    path: Path
    hero: str
    genre: str
    rating: str
    turn: str
    world_date: str
    scene: str
    life: str
    played: float          # mtime of STATE.md
    excerpt: str           # tail of the latest turn's prose
    skill_save: bool = False   # a .md folder the app has not opened yet (no game.db): imported on load


def _table(path) -> dict[str, str]:
    """`| field | value |` rows of a markdown file -> dict (first occurrence wins)."""
    out: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\|\s*([A-Za-z_][\w ]*?)\s*\|\s*(.*?)\s*\|\s*$", line)
            if m and m.group(1) not in out and m.group(1) not in ("field", "---"):
                out[m.group(1)] = m.group(2)
    except OSError:
        pass
    return out


def _hero(path: Path) -> str:
    try:
        first = path.read_text(encoding="utf-8", errors="replace").splitlines()[0]
        return first.split("—", 1)[1].strip() if "—" in first else ""
    except (OSError, IndexError):
        return ""


def _latest_turn(game: Path) -> Path | None:
    turns = sorted(game.glob("TURNS/*.md")) or sorted(game.glob("book-*/TURNS/*.md"))
    return turns[-1] if turns else None


def _excerpt(turn: Path | None, limit: int = 420) -> str:
    if turn is None:
        return ""
    try:
        text = turn.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    # prose = plain paragraphs (skip headings, tables, op blocks, code)
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text)
             if p.strip() and not p.lstrip().startswith(("#", "|", "-", ">", "<!--", "*[", "`"))]
    prose = " ".join(paras[-3:])
    prose = re.sub(r"[*_`]", "", prose)
    return ("…" + prose[-limit:]) if len(prose) > limit else prose


def first(s: str, n: int = 60) -> str:
    s = s.split(";")[0].strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _date(c, st: dict) -> str:
    """The card's date in the HUD's one format (hud.date: the code clock; = rust saves via Hud::load)."""
    try:
        from ..ui import hud
        return hud.date(c, st)
    except Exception:   # noqa: BLE001 - a damaged save still lists, with its date as written
        return st.get("world_date", "").strip().strip("\"'")


def scan(games_dir: str | Path) -> list[SaveInfo]:
    root = Path(games_dir)
    out: list[SaveInfo] = []
    try:
        dirs = [d for d in root.iterdir() if d.is_dir() and not d.name.startswith(".")
                and ((d / store.DB_NAME).is_file() or (d / "STATE.md").is_file())]
    except OSError:
        return out
    for d in dirs:
        c = store.campaign_root(d)        # game.db when the app has it, else the skill's .md folder
        if not (c / "STATE.md").is_file():
            continue
        st, cp = _table(c / "STATE.md"), _table(c / "CAMPAIGN.md")
        out.append(SaveInfo(
            slug=d.name, path=d,
            hero=_hero(c / "CHARACTER.md") or st.get("character_id", "?"),
            genre=first(cp.get("genre", ""), 48) or "—",
            rating=engine_native.clamp_rating(cp) or "standard",
            turn=st.get("last_turn", "T0000"),
            world_date=_date(c, st),
            scene=first(st.get("scene", ""), 80),
            life=st.get("life_state", "alive"),
            played=(c / "STATE.md").stat().st_mtime,
            excerpt=_excerpt(_latest_turn(c)),
            skill_save=not store.is_save(c),
        ))
    return sorted(out, key=lambda s: s.played, reverse=True)


def trash(save: SaveInfo) -> Path:
    dst = save.path.parent / ".trash" / f"{save.slug}-{time.strftime('%Y%m%d-%H%M%S')}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    store.close_dir(save.path)          # Windows cannot move a folder with an open game.db
    shutil.move(str(save.path), str(dst))
    return dst


def demo() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        g = Path(t) / "ember-road"
        (g / "TURNS").mkdir(parents=True)
        (g / "STATE.md").write_text("# STATE\n| field | value |\n|---|---|\n| last_turn | T0012 |\n"
                                    "| world_date | 3 Frostmonth |\n| scene | The ferry; storm rising; crew uneasy |\n"
                                    "| life_state | alive |\n", encoding="utf-8")
        (g / "CHARACTER.md").write_text("# CHARACTER — Mara Quill\n", encoding="utf-8")
        (g / "CAMPAIGN.md").write_text("| genre | Low fantasy; river trade |\n| content_rating | standard |\n", encoding="utf-8")
        (g / "TURNS" / "0012.md").write_text("# T0012\n| op | x |\n\nRain lashes the deck.\n\nThe ferryman looks away.\n", encoding="utf-8")
        (Path(t) / "notes").mkdir()                         # not a campaign
        s = scan(t)
        assert len(s) == 1 and s[0].hero == "Mara Quill" and s[0].turn == "T0012"
        assert s[0].genre == "Low fantasy" and s[0].scene == "The ferry"
        assert "ferryman" in s[0].excerpt and "op" not in s[0].excerpt
        moved = trash(s[0])
        assert moved.is_dir() and not g.exists() and scan(t) == []
    print("saves ok")


if __name__ == "__main__":
    demo()
