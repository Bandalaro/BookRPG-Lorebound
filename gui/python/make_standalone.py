"""Build-time: the Python desktop GUI as a Nuitka STANDALONE app (docs/features/release-v2-plan.md section 7):
gui/python/build/lorebound.dist/ (lorebound.exe + its folder) runs on a PC with no Python: python312.dll ships inside.
Never Nuitka module mode, never "needs Python".

Run with any Python 3.12:   py -3.12 gui\\python\\make_standalone.py
  - build venv gui/python/.buildenv: made from python.org Python 3.12 when missing, then synced every run to TOOLS +
    the dev venv's exact packages (gui/python/.venv pip freeze), so the build has what the GUI is tested with;
  - the repo's winlibs GCC (no MSVC on this machine); Nuitka's cache + temp under BOOKRPG_BUILD_TMP, as
    installer/build.cmd (default %TEMP%\\bookrpg-build; this laptop's C: is nearly full: point it at D:);
  - --jobs=2: the laptop is shared.

What ships: OUR code compiled to C: rpgtui, lorebound_gui and the sprite engine (spritegen's flat modules as top-level
modules, their anchor JSON beside them; engine._sg() imports them, no spritegen/ on disk), plus wx and the small deps.
The big public packages (BYTECODE) go in as bytecode inside the exe instead of C: same behaviour, hours less GCC.
Never ships: .py source, dev modules, test data, the plaintext prompts/, and no ART: assets/lpc stays outside the
dist (an audit decides what ships); the app finds it through RPGTUI_ART or beside / above the exe (lpc.art_dir), so a
built exe in its build folder plays with the repo's copy. No assets.blob at all: every effect is drawn at run time by
spritegen/effect.py (ui/fx.py + data/fx_tags.json), so its reader (art/assetpack.py) is left out and nothing in the
dist names the blob.
"""
import os
import pathlib
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent             # gui/python
ROOT = HERE.parents[1]
PKG = ROOT / "python" / "rpgtui"
SG = ROOT / "spritegen"
VENV = HERE / ".buildenv"
PY = VENV / "Scripts" / "python.exe"
BASE_PY = pathlib.Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Python" / "Python312" / "python.exe"   # python.org
DEV_PY = HERE / ".venv" / "Scripts" / "python.exe"
OUT = HERE / "build"
DIST = OUT / "lorebound.dist"
REPORT = OUT / "standalone-report.xml"                     # beside the dist, never in it
GCC = ROOT / "winlibs" / "mingw64" / "bin"
ICON = ROOT / "assets" / "icons" / "app-icon.ico"         # the exe's resource + beside it for the window (set_icon)
TOOLS = ("nuitka==4.3.5", "ordered-set==4.1.0", "zstandard==0.25.0")   # as python/.buildenv: proven with winlibs
SG_MODULES = ("character", "cloth", "hair", "face", "weapon", "anchors", "effect")   # effect: ui/fx.py's effects
SG_DATA = ("anchors.json", "face_anchors.json", "cloth_legs.json")
# lazy imports (core/client.py imports the providers inside functions; rich / textual / PIL load submodules by name)
INCLUDE = ("rpgtui", "lorebound_gui", "textual", "rich", "anthropic", "openai", "boto3", "botocore", "PIL",
           "httpx2", "httpcore2", "pydantic", "pydantic_core", "truststore")
WITH_DATA = ("textual", "rich")   # boto3 / botocore data: Nuitka's own package config ships it (data/, cacert.pem)
BYTECODE = ("anthropic", "openai", "botocore", "boto3", "s3transfer", "pydantic", "pydantic_core", "textual", "rich",
            "pygments", "PIL", "markdown_it")
DEV_MODULES = ("rpgtui.art.conformance", "rpgtui.bench_recall", "rpgtui.bench_immersion", "rpgtui.fakes",
               "rpgtui.art.assetpack")   # + the dead assets.blob reader: effects are drawn by spritegen/effect.py
DATA_DIRS = {ROOT / "gui" / "ui": "lorebound_gui/ui", **{PKG / d: f"rpgtui/{d}" for d in ("scenes", "backgrounds", "data")}}
TEST_NAMES = ("stage_parity.txt", "wipe_parity.txt", "parity_fixture.txt", "position_cases.txt",
              "redteam.json", "recall_questions.json", "art_standard.json", "pixelate_fixtures")   # as make_compiled.py


def test_data(p: pathlib.Path) -> bool:
    return p.name.endswith(("_vectors.json", "_parity.txt")) or p.name in TEST_NAMES


t0 = time.monotonic()
if not PY.is_file():
    subprocess.run([str(BASE_PY), "-m", "venv", str(VENV)], check=True)
pins = subprocess.run([str(DEV_PY), "-m", "pip", "freeze"], capture_output=True, text=True, check=True).stdout.split()
subprocess.run([str(PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", *TOOLS, *pins], check=True)

tmp = pathlib.Path(os.environ.get("BOOKRPG_BUILD_TMP") or pathlib.Path(tempfile.gettempdir()) / "bookrpg-build")
(tmp / "nuitka-cache").mkdir(parents=True, exist_ok=True)
env = dict(os.environ, PATH=f"{GCC}{os.pathsep}{os.environ['PATH']}", TMP=str(tmp), TEMP=str(tmp),
           NUITKA_CACHE_DIR=str(tmp / "nuitka-cache"),
           PYTHONPATH=os.pathsep.join(map(str, (HERE, ROOT / "python", SG))))   # + spritegen/ on the build's path
shutil.rmtree(DIST, ignore_errors=True)
t1 = time.monotonic()
subprocess.run([str(PY), "-m", "nuitka", "--mode=standalone", "--python-flag=-m", str(HERE / "lorebound_gui"),
                "--mingw64", "--assume-yes-for-downloads", "--jobs=2", "--lto=no", "--remove-output",
                f"--output-dir={OUT}", f"--output-folder-name={DIST.name}", "--output-filename=lorebound.exe",
                "--windows-console-mode=disable", f"--windows-icon-from-ico={ICON}",
                f"--include-data-files={ICON}=app-icon.ico",   # the window + taskbar icon (lorebound_gui.set_icon)
                "--company-name=Lorebound", "--product-name=Lorebound", "--file-description=Lorebound",
                "--file-version=2.0.1.0", "--product-version=2.0.1.0",
                *[f"--include-package={p}" for p in INCLUDE],
                *[f"--include-package-data={p}" for p in WITH_DATA],
                *[f"--include-module={m}" for m in SG_MODULES + ("wx.aui", "wx.propgrid", "wx.richtext", "wx.xrc")],
                "--include-module=wx._xml",   # wx._richtext / wx._xrc import it from C: Nuitka cannot see that import
                *[f"--noinclude-custom-mode={p}:bytecode" for p in BYTECODE],
                "--include-distribution-metadata=httpx2", "--include-distribution-metadata=httpcore2",  # version() at import
                "--nofollow-import-to=" + ",".join(DEV_MODULES + ("numpy", "tkinter")),   # dev/test only; unused by the app
                *[f"--include-data-files={PKG / f}=rpgtui/{f}" for f in ("skillpack.blob", "prompts.blob")],
                *[f"--include-data-files={SG / f}={f}" for f in SG_DATA],
                f"--report={REPORT}"], check=True, env=env, cwd=HERE)
t2 = time.monotonic()

# wx's DLLs need the VC++ 2015-2022 C++ runtime: Python brings vcruntime140(_1).dll, not msvcp140.dll, and Nuitka only
# copies it from a Visual Studio install (none here). App-local, so a PC without the VC++ redistributable starts too.
shutil.copy2(pathlib.Path(os.environ["SYSTEMROOT"]) / "System32" / "msvcp140.dll", DIST)
# the data folders, copied whole (test data pruned below): Nuitka's --include-data-dir silently leaves out .bin files,
# and those are the art's pixel data (scenes, backgrounds, the NPC kit's atlas.bin)
for src, dst in DATA_DIRS.items():
    shutil.copytree(src, DIST / dst, dirs_exist_ok=True)
for p in [p for p in DIST.rglob("*") if test_data(p) or p.suffix == ".pyi"]:   # test data + type stubs
    if p.is_dir():
        shutil.rmtree(p)
    elif p.exists():
        p.unlink()

# verify, do not trust: no source, no test data, no art, no dev module, our code compiled to C (not bytecode)
files = [p for p in DIST.rglob("*") if p.is_file()]
src = [p for p in files if p.suffix in (".py", ".pyc", ".pyi", ".c")]
assert not src, f"source in the dist: {src[:5]}"
assert not [p for p in DIST.rglob("*") if test_data(p)], "test data in the dist"
art = [p for p in DIST.rglob("*") if p.name in ("assets.blob", "lpc", "spritesheets")]
assert not art, f"art in the dist (outside until the art audit decides): {art[:5]}"
assert not (DIST / "rpgtui" / "prompts").exists(), "plaintext prompts/ shipped"
named = [p for p in files if b"assets.blob" in p.read_bytes()]   # the asset pack is gone: nothing loads or names it
assert not named, f"the dist still names assets.blob: {named[:5]}"
kinds = {m.get("name"): m.get("kind") for m in ET.parse(REPORT).iter("module")}
assert not set(DEV_MODULES) & set(kinds), f"dev modules compiled in: {set(DEV_MODULES) & set(kinds)}"
assert set(SG_MODULES) <= set(kinds), f"sprite engine missing: {set(SG_MODULES) - set(kinds)}"
ours = [n for n in kinds if n.split(".")[0] in ("rpgtui", "lorebound_gui") or n in SG_MODULES]
loose = [n for n in ours if kinds[n].startswith("Uncompiled")]
assert not loose, f"our code as bytecode, not C: {loose[:5]}"
mb = sum(p.stat().st_size for p in files) / 2**20
print(f"standalone -> {DIST / 'lorebound.exe'}: {len(files)} files, {mb:.0f} MB; {len(ours)} of our modules compiled; "
      f"venv sync {t1 - t0:.0f} s, nuitka {(t2 - t1) / 60:.1f} min")
