"""Build-time: the staged GM rules pack for the Rust exe (embedded via include_bytes!).

Run from rust/ before `cargo build`:  python make_skillpack.py   (also re-packs src/prompts.blob)
Same pack as the Python app: python/make_skillpack.py splits python/rpgtui/skill with
npm/tools/build-pack.mjs --app (needs Node) and seals it with the shared v2 cipher.
Ship-key sealed, not machine-bound: the exe stays a single self-contained file (user decision).
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
subprocess.run([sys.executable, str(HERE.parent / "python/make_skillpack.py"), str(HERE / "src/skillpack.blob")], check=True)
# the sealed prompts (src/prompts.blob, include_bytes! in prompts.rs); also writes python/rpgtui/prompts.blob
subprocess.run([sys.executable, str(HERE.parent / "python/make_promptpack.py")], check=True)
