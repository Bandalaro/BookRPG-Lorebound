"""Per-campaign library of player-imported pixel art (docs/features/player-assets.md, "Library").

    <campaign>/ASSETS/<id>.json   the converted Asset (pixelate.dumps; the source image is not kept)
    <campaign>/ASSETS.md          | id | tag | target | caption | size | source | added |

tag = hero | outfit:<slot> | item | weapon | background | scene | npc | skill ("item:Sword" is accepted and split
into tag "item" + target "Sword"). target = the save entity it binds to; matching ignores case, punctuation and an
entity prefix: "Castle Wolf" == "castle-wolf" == "place:castle-wolf". find() returns the newest match.
source = "file" | "url:<host>" | "clipboard". Twin: rust/src/art/assetlib.rs (same bytes on disk).

Self-check: python -m rpgtui.art.assetlib
"""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path

from . import pixelate
from ..core.store import P, write_atomic

KINDS = ("hero", "outfit", "item", "weapon", "background", "scene", "npc", "skill")
TARGET_OF = {"hero": "hero", "outfit": "rig", "npc": "rig", "item": "item", "weapon": "item", "skill": "item",
             "background": "background", "scene": "background"}
PREFIXES = ("place", "loc", "location", "npc", "item", "weapon", "node", "skill", "faction", "pc", "char", "scene")
HEAD = ("# ASSETS\n\nPlayer-imported pixel art for this campaign (art in ASSETS/<id>.json; presentation only).\n\n"
        "| id | tag | target | caption | size | source | added |\n|---|---|---|---|---|---|---|\n")
COLS = ("id", "tag", "target", "caption", "size", "source", "added")


def slug(s: str) -> str:
    out, dash = [], False
    for c in s.lower():
        if c.isascii() and c.isalnum():
            out.append(c)
            dash = False
        elif out and not dash:
            out.append("-")
            dash = True
    return "".join(out).strip("-")[:48].strip("-")


def norm_target(t: str) -> str:
    t = t.strip()
    head, sep, rest = t.partition(":")
    if sep and head.strip().lower() in PREFIXES:
        t = rest
    return slug(t)


def parse_tag(tag: str, target: str = "") -> tuple[str, str]:
    """-> (stored tag, target). Raises ValueError for unknown kinds / a missing target or outfit slot."""
    kind, _, sub = tag.strip().partition(":")
    kind = kind.strip().lower()
    sub = sub.strip()
    if kind not in KINDS:
        raise ValueError(f"tag must be one of {', '.join(KINDS)}")
    target = target.strip()
    if kind == "outfit":
        if not slug(sub):
            raise ValueError("outfit needs a slot, e.g. outfit:head")
        return "outfit:" + slug(sub), target or "hero"
    if sub and not target:
        target = sub
    if kind != "hero" and not target:
        raise ValueError(f"{kind} needs a target (what it belongs to)")
    return kind, target


def _cell(s: str) -> str:
    return " ".join(s.replace("|", "/").split())


def _today() -> str:
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def _atomic(p: Path, text: str) -> None:
    write_atomic(p, text)   # disk: temp + replace; game.db: one transaction


def entries(game_dir) -> list[dict]:
    p = P(game_dir) / "ASSETS.md"
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln.startswith("|"):
            continue
        cs = [c.strip() for c in ln.strip("|").split("|")]
        if len(cs) != len(COLS) or cs[0] in ("id", "") or cs[0].startswith("---"):
            continue
        out.append(dict(zip(COLS, cs)))
    return out


def _write_index(game_dir, rows: list[dict]) -> None:
    body = "".join("| " + " | ".join(_cell(r[c]) for c in COLS) + " |\n" for r in rows)
    _atomic(P(game_dir) / "ASSETS.md", HEAD + body)


def _write_art(game_dir, aid: str, asset: dict) -> None:
    _atomic(P(game_dir) / "ASSETS" / f"{aid}.json", pixelate.dumps(asset) + "\n")


def add(game_dir, asset: dict, tag: str, target: str = "", caption: str = "", source: str = "file",
        added: str | None = None) -> str:
    """New library entry -> its id (slug of tag + target, -2/-3.. when taken)."""
    tag, target = parse_tag(tag, target)
    rows = entries(game_dir)
    base = slug(tag + " " + norm_target(target)) or "asset"
    taken = {r["id"] for r in rows}
    aid, n = base, 1
    while aid in taken:
        n += 1
        aid = f"{base}-{n}"
    _write_art(game_dir, aid, asset)
    rows.append({"id": aid, "tag": tag, "target": target, "caption": caption, "size": f"{asset['w']}x{asset['h']}",
                 "source": source, "added": added or _today()})
    _write_index(game_dir, rows)
    return aid


def replace(game_dir, aid: str, asset: dict, caption: str | None = None, source: str | None = None,
            added: str | None = None) -> bool:
    rows = entries(game_dir)
    for r in rows:
        if r["id"] == aid:
            _write_art(game_dir, aid, asset)
            r["size"] = f"{asset['w']}x{asset['h']}"
            r["added"] = added or _today()
            if caption is not None:
                r["caption"] = caption
            if source is not None:
                r["source"] = source
            _write_index(game_dir, rows)
            return True
    return False


def remove(game_dir, aid: str) -> bool:
    rows = entries(game_dir)
    keep = [r for r in rows if r["id"] != aid]
    if len(keep) == len(rows):
        return False
    _write_index(game_dir, keep)
    (P(game_dir) / "ASSETS" / f"{aid}.json").unlink(missing_ok=True)
    return True


def find(game_dir, tag: str, target: str = "") -> dict | None:
    """Newest entry with this tag (and target, if given)."""
    kind, _, sub = tag.strip().partition(":")
    kind = kind.strip().lower()
    if kind == "outfit":
        want_tag, want = "outfit:" + slug(sub), norm_target(target) if target.strip() else ""
    else:
        want_tag, want = kind, norm_target(target or sub)
    for r in reversed(entries(game_dir)):
        if r["tag"] == want_tag and (not want or norm_target(r["target"]) == want):
            return r
    return None


def load(game_dir, aid: str) -> dict | None:
    p = P(game_dir) / "ASSETS" / f"{aid}.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None



# ---------------------------------------------------------------------------------------------- self-check
def script(game_dir) -> str:
    """Fixed op sequence shared with the rust test -> the resulting ASSETS.md text (vectors: "library")."""
    v = json.loads(pixelate.VECTORS.read_text(encoding="utf-8"))["cases"]
    item, bg, hero = v[3]["asset"], v[10]["asset"], v[0]["asset"]
    d = "2026-11-20"
    a = add(game_dir, bg, "background", "Castle Wolf", "wolf-head banner | grey walls", "url:example.com", d)
    b = add(game_dir, hero, "hero", "", "my look", "file", d)
    c = add(game_dir, item, "weapon:Moon Blade", "", "", "clipboard", d)
    e = add(game_dir, bg, "background", "place:castle-wolf", "night", "file", d)
    f = add(game_dir, hero, "outfit:Head", "", "iron helm", "file", d)
    assert (a, b, c, e, f) == ("background-castle-wolf", "hero", "weapon-moon-blade", "background-castle-wolf-2",
                               "outfit-head-hero")
    assert find(game_dir, "background", "CASTLE WOLF")["id"] == e
    assert find(game_dir, "background:castle-wolf")["id"] == e and find(game_dir, "hero")["id"] == b
    assert find(game_dir, "weapon", "moon blade")["id"] == c and find(game_dir, "item", "moon blade") is None
    assert find(game_dir, "outfit:head")["id"] == f and find(game_dir, "outfit:legs") is None
    assert remove(game_dir, e) and not remove(game_dir, e) and find(game_dir, "background", "Castle Wolf")["id"] == a
    assert replace(game_dir, c, item, caption="moonlit", added=d) and not replace(game_dir, "nope", item)
    assert load(game_dir, c) == item and load(game_dir, e) is None
    assert (P(game_dir) / "ASSETS" / f"{c}.json").read_text(encoding="utf-8") == pixelate.dumps(item) + "\n"
    return (P(game_dir) / "ASSETS.md").read_text(encoding="utf-8")


if __name__ == "__main__":
    import sys
    import tempfile
    assert slug("  Castle  Wolf! ") == "castle-wolf" and slug("Café") == "caf" and slug("!!") == ""
    assert norm_target("place:Castle Wolf") == norm_target("castle-wolf") == norm_target("Castle  Wolf")
    assert norm_target("Note: the key") == "note-the-key"
    assert parse_tag("Item:Rope") == ("item", "Rope") and parse_tag("hero") == ("hero", "")
    assert parse_tag("outfit:Torso", "Mara") == ("outfit:torso", "Mara")
    for bad in (("dragon", "x"), ("item", ""), ("outfit", "hero"), ("npc", " ")):
        try:
            parse_tag(*bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    with tempfile.TemporaryDirectory() as td:
        text = script(td)
        assert len(entries(td)) == 4 and "wolf-head banner / grey walls" in text
    vp = pixelate.VECTORS
    v = json.loads(vp.read_text(encoding="utf-8"))
    if "--write" in sys.argv:
        v["library"] = text
        vp.write_text(json.dumps(v, indent=1) + "\n", encoding="utf-8")
        print("wrote library vector")
    assert v.get("library") == text, "library vector differs: run --write"
    print("assetlib ok")
