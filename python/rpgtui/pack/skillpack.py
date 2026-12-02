"""Loads the GM rules pack into memory (decrypt-to-RAM; never written to disk at runtime).
Ships as a keyed, authenticated blob (skillpack.blob, v2 cipher in securepack.py) holding
{v:2, sections, stages, reduced}: the rules pre-split into sections and stage bundles by
`npm/tools/build-pack.mjs --app` (run via make_skillpack.py). Served by tools.Sandbox.

Protection ceiling is documented in securepack.py: the ship key is embedded, so this stops
casual blob inspection/tampering, not a determined RE; machine-binding (installer rewrap) adds
the offline anti-redistribution lever. True protection remains server-side (declined).
"""
from __future__ import annotations
import json
from pathlib import Path

from . import securepack

PKG = Path(__file__).resolve().parent.parent
BLOB = PKG / "skillpack.blob"


def load() -> dict:
    """The rules pack, or {} if the blob is missing (dev: run make_skillpack.py).
    Raises ValueError if the blob fails authentication (tampered / wrong machine)."""
    if not BLOB.is_file():
        return {}
    return json.loads(securepack.open_pack(BLOB.read_bytes(), PKG).decode("utf-8"))
