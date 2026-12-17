"""Every text the app sends a model as instructions, sealed like the GM rules (docs/features/sealed-prompts.md).

Source of truth: rpgtui/prompts/<area>/<name>.md (exact text + ONE trailing LF that is stripped on load). The data
JSON files keep their structure and hold "@prompt:<area>/<name>" where a prompt was; loaders call resolve_tree().
make_promptpack.py seals the folder into prompts.blob (securepack v2, ship key; the installer machine-binds it) for
this package and for rust/src (include_bytes!). Twin: rust/src/ai/prompts.rs.

Source order: prompts.blob when present (decrypt-to-RAM) -> the plaintext folder, dev only (no blob, not compiled).
After editing a .md, re-run make_promptpack.py: while a blob exists, it wins over the folder.
"""
from __future__ import annotations
import json
from functools import lru_cache
from pathlib import Path

from ..pack import securepack

PKG = Path(__file__).resolve().parent.parent
BLOB = PKG / "prompts.blob"
DIR = PKG / "prompts"
REF = "@prompt:"


def folder(root: Path = DIR) -> dict[str, str]:
    """{id: text} from the plaintext folder (the packer's input)."""
    out = {}
    for p in sorted(root.rglob("*.md")):
        t = p.read_bytes().decode("utf-8").replace("\r\n", "\n")   # an editor's CRLF never reaches a prompt
        out[p.relative_to(root).with_suffix("").as_posix()] = t[:-1] if t.endswith("\n") else t
    return out


@lru_cache(maxsize=1)
def _all() -> dict[str, str]:
    if BLOB.is_file():
        return json.loads(securepack.open_pack(BLOB.read_bytes(), PKG).decode("utf-8"))
    if "__compiled__" in globals():   # Nuitka build: the plaintext folder never ships
        raise RuntimeError("prompts.blob is missing: reinstall BookRPG")
    return folder()


def get(pid: str) -> str:
    try:
        return _all()[pid]
    except KeyError:
        raise KeyError(f"unknown prompt {pid!r} (re-run make_promptpack.py?)") from None


def resolve(v):
    """A "@prompt:<id>" string -> its text; anything else unchanged."""
    return get(v[len(REF):]) if isinstance(v, str) and v.startswith(REF) else v


def resolve_tree(v):
    """resolve() on every string of a parsed JSON value (dicts / lists rebuilt, order kept)."""
    if isinstance(v, dict):
        return {k: resolve_tree(x) for k, x in v.items()}
    if isinstance(v, list):
        return [resolve_tree(x) for x in v]
    return resolve(v)


def refs(v) -> list[str]:
    """Every prompt id referenced in a parsed JSON value."""
    if isinstance(v, dict):
        return [r for x in v.values() for r in refs(x)]
    if isinstance(v, list):
        return [r for x in v for r in refs(x)]
    return [v[len(REF):]] if isinstance(v, str) and v.startswith(REF) else []


def _demo() -> None:
    data = PKG / "data"
    used = {r for f in data.glob("*.json") for r in refs(json.loads(f.read_text(encoding="utf-8")))}
    loaded = _all()
    missing = sorted(used - set(loaded))
    assert not missing, f"unresolved @prompt ids: {missing}"
    for r in used:
        assert REF not in loaded[r], r
    if DIR.is_dir():
        fold = folder()
        assert set(used) <= set(fold), "every JSON reference has a .md file"
        if BLOB.is_file():
            assert loaded == fold, "prompts.blob is stale: re-run make_promptpack.py"
        rust = PKG.parent.parent / "rust" / "src" / "prompts.blob"
        if rust.is_file():
            assert json.loads(securepack.open_(rust.read_bytes(), securepack.ship_key())) == fold, \
                "rust/src/prompts.blob is stale: re-run make_promptpack.py"
    assert resolve("plain") == "plain" and resolve(3) == 3
    assert resolve_tree({"a": [REF + "tools/repeat", 1]})["a"][0] == get("tools/repeat")
    print(f"prompts self-check OK — {len(loaded)} prompts, {len(used)} JSON references, "
          f"source={'blob' if BLOB.is_file() else 'folder'}")


if __name__ == "__main__":
    _demo()
