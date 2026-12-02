"""Loads fx sprite assets into memory (decrypt-to-RAM). Ships as a keyed, authenticated blob
(assets.blob, v2 cipher in securepack.py); falls back to the plaintext <repo>/assets/fx/ folder
during development.

Mirror of skillpack.py but for BINARY assets: the blob is JSON {relpath: base64}. Same honest
ceiling (securepack.py): stops casual inspection/tampering, not a determined RE; machine-binding
is the offline anti-redistribution lever.
"""
from __future__ import annotations
import base64
import json
from functools import lru_cache
from pathlib import Path

from ..pack import securepack

PKG = Path(__file__).resolve().parent.parent
BLOB = PKG / "assets.blob"
ASSETS_DIR = PKG.parents[1] / "assets" / "fx"   # dev fallback: <repo>/assets/fx


@lru_cache(maxsize=1)
def load() -> dict[str, bytes]:
    """Return {relpath: bytes} for every packed asset, from blob if present else disk."""
    if BLOB.is_file():
        d = json.loads(securepack.open_pack(BLOB.read_bytes(), PKG).decode("utf-8"))
        return {k: base64.b64decode(v) for k, v in d.items()}
    out: dict[str, bytes] = {}
    if ASSETS_DIR.is_dir():
        for p in ASSETS_DIR.rglob("*"):
            if p.is_file():
                out[p.relative_to(ASSETS_DIR).as_posix()] = p.read_bytes()
    return out
