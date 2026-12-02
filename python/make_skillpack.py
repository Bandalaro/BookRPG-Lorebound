"""Build-time: split rpgtui/skill into the staged rules pack and seal it.

Run from python/:  python make_skillpack.py [out.blob]      (default rpgtui/skillpack.blob)
Needs Node (build machine only): the split + stage maps live in one place,
npm/tools/build-pack.mjs --app (APP_STAGES / APP_REDUCED), shared with the Rust packer.

Sealed with the ship key (openable on any machine); the installer re-wraps to a machine-bound
key at install time. Ceiling documented in rpgtui/pack/securepack.py.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rpgtui.pack import securepack  # noqa: E402


def build_json() -> bytes:
    with tempfile.TemporaryDirectory() as d:
        out = pathlib.Path(d) / "pack.json"
        subprocess.run(["node", str(HERE.parent / "npm/tools/build-pack.mjs"), "--app",
                        "--src", str(HERE / "rpgtui/skill"), "--json", str(out)], check=True)
        return out.read_bytes()


if __name__ == "__main__":
    data = build_json()
    pack = json.loads(data)
    assert all(pack["stages"][k] for k in pack["stages"]), "every stage has rules"
    dest = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "rpgtui/skillpack.blob"
    enc = securepack.seal(data, securepack.ship_key())
    dest.write_bytes(enc)
    print(f"packed {len(pack['sections'])} sections, {len(pack['stages'])} stages -> {dest} ({len(enc)} bytes, v2 sealed)")
