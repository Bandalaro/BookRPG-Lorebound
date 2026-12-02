"""Pack shipped art JSON into the "pxb/1" binary format (lossless; pixels are identical).

Format, per asset `<name>.json` + `<name>.bin`:
  <name>.json  the same document as before, except every image node's `"rows": [hex strings]` is replaced
               by `"px": [offset, w, h]`; the top level gains `"pxb": 1` (and `"tokens"` for token atlases).
  <name>.bin   zlib(level 9) of all images' bytes, concatenated in document order. Image i is
               raw[offset : offset + w*h], row-major: pixel (x, y) = raw[offset + y*w + x].
Byte meaning:
  - plain palette art (scenes, backgrounds, stage):  byte = palette index (0..254), 255 = transparent ("..").
  - token atlases (npc kit: "p0", "x9", ...):        byte = index into the top-level "tokens" list
                                                      (tokens[0] is always "..", i.e. transparent).
The authoring copies under assets/pixel/ stay hex JSON (human-readable); only the app copies are packed.

  python pack_art.py pack   <file.json>...   # in place: rewrites file.json, writes file.bin
  python pack_art.py unpack <file.json>...   # print the hex-JSON form (round-trip check / to read one)
  python pack_art.py ship [stage]            # copy the bake output into python/rpgtui and pack it (build.py runs it)
  python pack_art.py check                   # self-check
"""
import json
import shutil
import sys
import zlib
from pathlib import Path

HEX = set("0123456789abcdef")


def _is_img(n):
    r = n.get("rows") if isinstance(n, dict) else None
    return isinstance(r, list) and r and all(isinstance(s, str) for s in r)


def _images(node):
    """Yield every image node, in document order (dict insertion order)."""
    if isinstance(node, dict):
        if _is_img(node):
            yield node
        for v in node.values():
            yield from _images(v)
    elif isinstance(node, list):
        for v in node:
            yield from _images(v)


def pack_doc(doc):
    """doc (hex rows) -> (doc with px refs, raw bytes). Mutates doc."""
    imgs = list(_images(doc))
    toks = {t for n in imgs for r in n["rows"] for t in (r[i:i + 2] for i in range(0, len(r), 2))}
    plain = all(t == ".." or set(t) <= HEX for t in toks)
    if plain:
        code = {t: (255 if t == ".." else int(t, 16)) for t in toks}
        assert all(v < 255 for t, v in code.items() if t != ".."), "palette index 255 is reserved"
    else:
        table = [".."] + sorted(toks - {".."})
        assert len(table) <= 256
        code = {t: i for i, t in enumerate(table)}
        doc["tokens"] = table
    raw = bytearray()
    for n in imgs:
        rows = n.pop("rows")
        h, w = len(rows), len(rows[0]) // 2
        assert all(len(r) == 2 * w for r in rows), "ragged rows"
        n["px"] = [len(raw), w, h]
        for r in rows:
            raw += bytes(code[r[i:i + 2]] for i in range(0, len(r), 2))
    doc["pxb"] = 1
    return doc, bytes(raw)


def unpack_doc(doc, raw):
    """Inverse of pack_doc: px refs -> hex rows (for reading / round-trip checks)."""
    toks = doc.pop("tokens", None)
    doc.pop("pxb", None)
    dec = (lambda b: toks[b]) if toks else (lambda b: ".." if b == 255 else f"{b:02x}")
    stack = [doc]
    while stack:
        n = stack.pop()
        if isinstance(n, dict):
            if "px" in n and isinstance(n["px"], list) and len(n["px"]) == 3:
                o, w, h = n.pop("px")
                n["rows"] = ["".join(dec(b) for b in raw[o + y * w:o + (y + 1) * w]) for y in range(h)]
            stack.extend(n.values())
        elif isinstance(n, list):
            stack.extend(n)
    return doc


def _same(a, b):
    """Same content, recursively."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def pack_file(p):
    p = Path(p)
    doc = json.loads(p.read_text(encoding="utf-8"))
    if doc.get("pxb"):
        return 0, 0
    orig = json.loads(json.dumps(doc))
    out, raw = pack_doc(doc)
    z = zlib.compress(raw, 9)
    assert _same(unpack_doc(json.loads(json.dumps(out)), zlib.decompress(z)), orig), f"round-trip {p}"
    before = p.stat().st_size
    p.with_suffix(".bin").write_bytes(z)
    p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return before, p.stat().st_size + len(z)


def load(p):
    """(doc, raw bytes) for a packed asset."""
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")), zlib.decompress(p.with_suffix(".bin").read_bytes())


ROOT = Path(__file__).resolve().parents[1]                  # assets/pixel/
APP = ROOT.parents[1] / "python" / "rpgtui"                  # the ONE shipped copy: Rust embeds these files too
SHIP = {"sprites": "scenes", "backgrounds": "backgrounds", "backgrounds/stage": "backgrounds/stage"}


def ship(dirs=tuple(SHIP)):
    """Bake output (hex JSON) -> python/rpgtui/<dir>/<name>.json + .bin, packed. Returns the files written."""
    out = []
    for src in dirs:
        for f in sorted((ROOT / src).glob("*.json")):
            dst = APP / SHIP[src] / f.name
            shutil.copyfile(f, dst)
            pack_file(dst)
            out.append(dst)
    return out


def check():
    doc = {"palette": ["#000000", "#ffffff"], "frames": [{"ms": 9, "rows": ["0001", "..00"]}],
           "over": {"rows": ["01"]}}
    out, raw = pack_doc(json.loads(json.dumps(doc)))
    assert out["frames"][0]["px"] == [0, 2, 2] and out["over"]["px"] == [4, 1, 1]
    assert raw == bytes([0, 1, 255, 0, 1]), raw
    assert _same(unpack_doc(out, raw), doc)
    tok = {"parts": {"a": {"rows": ["p0..", "x9p0"]}}}
    out, raw = pack_doc(json.loads(json.dumps(tok)))
    assert out["tokens"] == ["..", "p0", "x9"] and raw == bytes([1, 0, 2, 1])
    assert _same(unpack_doc(out, raw), tok)
    print("pack_art: ok")


if __name__ == "__main__":
    cmd, files = (sys.argv[1:2] or ["check"])[0], sys.argv[2:]
    if cmd == "pack":
        tb = ta = 0
        for f in files:
            b, a = pack_file(f)
            tb, ta = tb + b, ta + a
        print(f"packed {len(files)} files: {tb / 1e6:.2f} MB -> {ta / 1e6:.2f} MB")
    elif cmd == "ship":
        print(f"shipped {len(ship(('backgrounds/stage',) if files == ['stage'] else tuple(SHIP)))} packed files to {APP}")
    elif cmd == "unpack":
        for f in files:
            print(json.dumps(unpack_doc(*load(f)), ensure_ascii=False, indent=1))
    else:
        check()
