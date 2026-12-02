"""pxb/1 art: <name>.json (the document, each image node has "px": [offset, w, h]) + <name>.bin
(zlib of every image's bytes). Pixel (x, y) = raw[offset + y*w + x]. Spec: assets/pixel/src/pack_art.py.
Plain art: byte = palette index, 255 = clear. Token atlas (npc kit): byte = index into doc["tokens"], 0 = clear.
A plain hex-JSON file (no "pxb") still loads: its image nodes keep "rows" and raw is b"".

Self-check: python -m rpgtui.art.artbin
"""
from __future__ import annotations

import json
import zlib
from pathlib import Path


def load(path) -> tuple[dict, bytes]:
    """(doc, raw image bytes) for a packed asset; (doc, b"") for a hex-JSON one."""
    p = Path(path)
    doc = json.loads(p.read_text(encoding="utf-8"))
    return doc, zlib.decompress(p.with_suffix(".bin").read_bytes()) if doc.get("pxb") else b""


def rows(node: dict, raw: bytes) -> list:
    """An image node -> its rows of byte values. Hex rows map ".." to 255, like the packer."""
    if "px" in node:
        o, w, h = node["px"]
        return [raw[o + y * w:o + y * w + w] for y in range(h)]
    return [[255 if r[i:i + 2] == ".." else int(r[i:i + 2], 16) for i in range(0, len(r), 2)] for r in node["rows"]]


def grid(node: dict, raw: bytes, pal, clear: int = 255) -> list[list]:
    """An image node -> rows of pal[byte], None where byte == clear."""
    return [[None if b == clear else pal[b] for b in r] for r in rows(node, raw)]


def demo() -> None:
    hexd = {"rows": ["0001", "..02"]}
    raw = bytes([0, 1, 255, 2])
    assert grid({"px": [0, 2, 2]}, raw, "abc") == grid(hexd, b"", "abc") == [["a", "b"], [None, "c"]]
    assert grid({"px": [1, 1, 3]}, bytes([9, 0, 1, 2]), [None, "p0", "x9"], 0) == [[None], ["p0"], ["x9"]]
    print("artbin ok")


if __name__ == "__main__":
    demo()
