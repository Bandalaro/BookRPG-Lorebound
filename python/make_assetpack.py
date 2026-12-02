"""Build-time: pack <repo>/assets/fx into a keyed, authenticated blob the app loads at runtime.

Run from python/:  python make_assetpack.py
Produces rpgtui/assets.blob (v2 cipher, JSON {relpath: base64(bytes)} sealed with the ship key).

Sealed with the ship key (openable on any machine) — the installer re-wraps to a machine-bound
key at install time. Ceiling documented in rpgtui/pack/securepack.py.
"""
import base64
import json
import pathlib

from rpgtui.pack import securepack

root = pathlib.Path(__file__).resolve().parents[1] / "assets" / "fx"   # repo assets/fx
pack = {p.relative_to(root).as_posix(): base64.b64encode(p.read_bytes()).decode("ascii")
        for p in sorted(root.rglob("*")) if p.is_file()}

data = json.dumps(pack).encode("utf-8")
enc = securepack.seal(data, securepack.ship_key())
out = pathlib.Path("rpgtui/assets.blob")
out.write_bytes(enc)
print(f"packed {len(pack)} assets -> {out} ({len(enc)} bytes, v2 sealed)")
