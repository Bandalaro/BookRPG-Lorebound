"""Build-time: seal rpgtui/prompts/ (every AI prompt, one .md each) into prompts.blob.

Run from anywhere:  python python/make_promptpack.py
Writes python/rpgtui/prompts.blob (the installer machine-binds it) and rust/src/prompts.blob (include_bytes!).
Both are JSON {id: text} sealed with the ship key (securepack v2). Re-run after editing any prompt .md.
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rpgtui.ai import prompts  # noqa: E402
from rpgtui.pack import securepack  # noqa: E402

if __name__ == "__main__":
    pack = prompts.folder()
    assert pack, "no prompts found"
    data = json.dumps(pack, ensure_ascii=False, sort_keys=True).encode("utf-8")
    for dest in (HERE / "rpgtui" / "prompts.blob", HERE.parent / "rust" / "src" / "prompts.blob"):
        dest.write_bytes(securepack.seal(data, securepack.ship_key()))
        print(f"packed {len(pack)} prompts -> {dest}")
