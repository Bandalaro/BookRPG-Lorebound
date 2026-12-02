"""Build-time: compile the rpgtui package with Nuitka into one extension module (.pyd).

Run from python/:  .buildenv\\Scripts\\python.exe make_compiled.py
  (build venv:  py -3.12 -m venv .buildenv && .buildenv\\Scripts\\python -m pip install nuitka ordered-set zstandard)
Uses the repo's bundled winlibs GCC (no MSVC on this machine; no Nuitka compiler download).

Output: build/compiled/rpgtui.cp312-win_amd64.pyd plus build/compiled/rpgtui/ holding only the
DATA files (blobs, scenes, backgrounds, data; never the plaintext prompts/ folder). No .py and no __init__.py ship, so
`python -m rpgtui` imports the .pyd. The installer ships this folder instead of rpgtui/*.py.
Target Python must match the build Python (3.12, 64-bit).
"""
import os
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
PKG = HERE / "rpgtui"
OUT = HERE / "build" / "compiled"
GCC = HERE.parent / "winlibs" / "mingw64" / "bin"
DATA_DIRS = ("scenes", "backgrounds", "data")
DATA_FILES = ("skillpack.blob", "assets.blob", "prompts.blob")   # rpgtui/prompts/ (plaintext) never ships
# test-only data (vectors, parity files, fixtures, the art-standard table): read by self-checks and cargo test only
TEST_NAMES = ("stage_parity.txt", "wipe_parity.txt", "parity_fixture.txt", "position_cases.txt",
              "redteam.json", "recall_questions.json", "art_standard.json", "pixelate_fixtures")
TEST_DATA = shutil.ignore_patterns("*_vectors.json", "*_parity.txt", *TEST_NAMES)
DEV_MODULES = ("rpgtui.art.conformance", "rpgtui.bench_recall", "rpgtui.bench_immersion", "rpgtui.fakes")
REPORT = HERE / "build" / "compiled-report.xml"   # outside OUT, so it never ships

env = dict(os.environ, PATH=f"{GCC}{os.pathsep}{os.environ['PATH']}")
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
subprocess.run([sys.executable, "-m", "nuitka", "--mode=module", str(PKG), "--include-package=rpgtui",
                "--nofollow-import-to=textual,rich,anthropic,openai,boto3,botocore,PIL",
                "--nofollow-import-to=" + ",".join(DEV_MODULES),   # dev/test only (art check, benches, fakes): never ship
                f"--report={REPORT}",
                "--mingw64", "--assume-yes-for-downloads", "--remove-output",
                f"--output-dir={OUT}"], check=True, env=env, cwd=HERE)
data = OUT / "rpgtui"
for d in DATA_DIRS:
    shutil.copytree(PKG / d, data / d, ignore=TEST_DATA)
for f in DATA_FILES:
    shutil.copy2(PKG / f, data / f)
for stub in OUT.glob("*.pyi"):
    stub.unlink()   # type-hint stub listing our module names; not needed at runtime
leftovers = [p for p in OUT.rglob("*") if p.suffix in (".py", ".c", ".pyi")]
assert not leftovers, f"source left in output: {leftovers[:5]}"
# verify 1-3, do not trust them: no dev module compiled in, no test data copied
import xml.etree.ElementTree as ET
mods = {m.get("name") for m in ET.parse(REPORT).iter("module")}
dev = set(DEV_MODULES) & mods
assert not dev, f"dev modules compiled in: {dev}"
bad = [p for p in data.rglob("*") if p.name.endswith(("_vectors.json", "_parity.txt")) or p.name in TEST_NAMES]
assert not bad, f"test data shipped: {bad[:5]}"
print("compiled ->", next(OUT.glob("rpgtui*.pyd")), "+ data in", data)
