"""Build THIRD_PARTY_NOTICES.txt (repo root) from what actually ships. Run before every release:
    python docs/legal/make_notices.py
Sources (all local; cargo may fetch a crate it has not cached yet):
  - Rust: `cargo metadata` over gui/rust/ (normal deps only = linked into lorebound-gui.exe) + each crate's licence files from
    the cargo registry cache (~/.cargo/registry/src/*/<crate>-<version>/LICENSE*, COPYING*).
  - Python: every package in gui/python/.venv (what make_standalone.py builds with, minus NOT_SHIPPED), licence files
    from its .dist-info.
  - wxWidgets + the libraries inside it: licence files from the wx source tree the Rust GUI links (gui/rust/env.ps1).
  - Fixed texts in docs/legal/texts/: Node.js (inside lorebound.exe), the website fonts (SIL OFL 1.1), winpthreads
    (MinGW-w64 runtime linked into the Rust exe).
  - LPC art: a summary (licences, author count, licence links) from assets/lpc/CREDITS.csv; per-file rows stay there.
Identical licence texts are printed once and referenced by every package that uses them."""
from __future__ import annotations

import hashlib
import importlib.metadata as md
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEXTS = Path(__file__).parent / "texts"
OUT = ROOT / "THIRD_PARTY_NOTICES.txt"
LIC = re.compile(r"^(LICEN[CS]E|COPYING|COPYRIGHT|NOTICE|UNLICENSE)", re.I)


def rust_crates() -> list[dict]:
    env = dict(os.environ, PATH=str(ROOT / "winlibs" / "mingw64" / "bin") + os.pathsep + os.environ.get("PATH", ""))
    raw = subprocess.run(["rustup", "run", "stable-x86_64-pc-windows-gnu", "cargo", "metadata", "--format-version", "1",
                          "--locked", "--filter-platform", "x86_64-pc-windows-gnu"], cwd=ROOT / "gui" / "rust", env=env,
                         capture_output=True, check=True).stdout
    m = json.loads(raw)
    nodes = {n["id"]: n for n in m["resolve"]["nodes"]}
    pk = {p["id"]: p for p in m["packages"]}
    root, seen, stack = m["resolve"]["root"], set(), [m["resolve"]["root"]]
    while stack:
        i = stack.pop()
        if i in seen:
            continue
        seen.add(i)
        stack += [d["pkg"] for d in nodes[i]["deps"] if any(k["kind"] is None for k in d["dep_kinds"])]
    out = []
    for i in sorted((i for i in seen if pk[i]["source"]), key=lambda i: (pk[i]["name"], pk[i]["version"])):
        p = pk[i]
        d = Path(p["manifest_path"]).parent
        files = sorted(f for f in d.iterdir() if f.is_file() and LIC.match(f.name))
        out.append({"name": p["name"], "version": p["version"], "license": p.get("license") or "see files",
                    "url": p.get("repository") or "", "texts": [f.read_text(encoding="utf-8", errors="replace") for f in files]})
    return out


SITE = ROOT / "gui" / "python" / ".venv" / "Lib" / "site-packages"
BUILD_SITE = ROOT / "gui" / "python" / ".buildenv" / "Lib" / "site-packages"
WX = ROOT / "gui-spike" / "rust" / "target" / "release" / "wxWidgets"   # gui/rust/env.ps1 WXWIDGETS_DIR
PY312 = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Python" / "Python312"
NOT_SHIPPED = ("pip", "numpy")   # make_standalone.py: dev / test only


def python_packages() -> list[dict]:
    out = []
    for d in md.distributions(path=[str(SITE)]):
        if d.metadata["Name"].lower() in NOT_SHIPPED:
            continue
        files = [f for f in (d.files or []) if ".dist-info" in str(f) and LIC.match(Path(str(f)).name)]
        lic = d.metadata.get("License-Expression") or (d.metadata.get("License") or "").split("\n")[0] or \
            ", ".join(c.split("::")[-1].strip() for c in d.metadata.get_all("Classifier") or [] if c.startswith("License"))
        out.append({"name": d.metadata["Name"], "version": d.version, "license": lic or "see files",
                    "url": d.metadata.get("Home-page") or "",
                    "texts": [Path(d.locate_file(f)).read_text(encoding="utf-8", errors="replace") for f in files]})
    assert any(x["name"].lower() == "wxpython" for x in out), "gui/python/.venv is not the GUI's"
    return sorted(out, key=lambda x: x["name"].lower())


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def wx_and_runtimes() -> list[dict]:
    """The GUI toolkit and the runtimes both desktop apps carry (missing from the notices until 2.0.1)."""
    both = "both desktop apps (linked into lorebound-gui.exe; DLLs beside lorebound.exe)"
    nuitka = next(BUILD_SITE.glob("nuitka-*.dist-info"))
    lib = lambda name, lic, url, *f: {"name": f"{name} (inside wxWidgets)", "version": "", "license": lic, "url": url,  # noqa: E731
                                      "where": both, "texts": [_read(WX / x) for x in f]}
    return [
        {"name": "wxWidgets", "version": "3.3", "license": "wxWindows Library Licence 3.1 (LGPL with an exception for binaries)",
         "url": "https://www.wxwidgets.org", "where": both, "texts": [_read(WX / "docs" / "licence.txt")]},
        lib("libpng", "libpng-2.0", "http://www.libpng.org", "src/png/LICENSE"),
        lib("zlib", "Zlib", "https://zlib.net", "src/zlib/LICENSE"),
        lib("Expat", "MIT", "https://libexpat.github.io", "src/expat/expat/COPYING"),
        lib("libtiff", "libtiff", "https://libtiff.gitlab.io/libtiff/", "src/tiff/LICENSE.md"),
        dict(lib("libjpeg", "IJG", "https://ijg.org"),
             texts=["This software is based in part on the work of the Independent JPEG Group."]),
        lib("libwebp", "BSD-3-Clause", "https://chromium.googlesource.com/webm/libwebp", "3rdparty/libwebp/COPYING"),
        lib("PCRE2", "BSD-3-Clause", "https://www.pcre.org", "3rdparty/pcre/LICENCE.md"),
        lib("NanoSVG", "Zlib", "https://github.com/memononen/nanosvg", "3rdparty/nanosvg/LICENSE.txt"),
        lib("LunaSVG and PlutoVG", "MIT", "https://github.com/sammycage/lunasvg", "3rdparty/lunasvg/LICENSE", "3rdparty/lunasvg/plutovg/LICENSE"),
        lib("Scintilla and Lexilla", "HPND", "https://www.scintilla.org", "src/stc/scintilla/License.txt", "src/stc/lexilla/License.txt"),
        {"name": "Python", "version": "3.12", "license": "PSF-2.0 + bundled libraries (OpenSSL, libffi, bzip2, xz, ...)",
         "url": "https://www.python.org", "where": "the Python edition's own runtime", "texts": [_read(PY312 / "LICENSE.txt")]},
        {"name": "Nuitka runtime", "version": nuitka.name.split("-")[1].removesuffix(".dist"), "license": "see licence text",
         "url": "https://nuitka.net", "where": "compiled into lorebound.exe (Python edition)",
         "texts": [_read(nuitka / "licenses" / "LICENSE-RUNTIME.txt")]},
        {"name": "Microsoft Visual C++ runtime", "version": "", "license": "Microsoft redistributable terms",
         "url": "https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files",
         "where": "msvcp140.dll, vcruntime140.dll, vcruntime140_1.dll (Python edition)",
         "texts": ["Copyright (c) Microsoft Corporation. Distributed unmodified as redistributable code."]},
    ]


FIXED = [
    {"name": "Node.js", "version": "24.12.0", "license": "MIT + bundled third-party licences",
     "url": "https://nodejs.org", "where": "inside lorebound.exe (the skill binary, Node SEA)",
     "texts": [(TEXTS / "nodejs-v24.12.0-LICENSE.txt").read_text(encoding="utf-8")]},
    {"name": "winpthreads (MinGW-w64)", "version": "", "license": "MIT-style", "url": "https://www.mingw-w64.org",
     "where": "statically linked into lorebound-gui.exe", "texts": [(TEXTS / "winpthreads-COPYING.txt").read_text(encoding="utf-8")]},
    {"name": "GCC runtime (libgcc, libstdc++)", "version": "", "license": "GPL-3.0 WITH GCC-exception-3.1",
     "url": "https://gcc.gnu.org", "where": "statically linked into lorebound-gui.exe",
     "texts": ["The GCC Runtime Library Exception lets independent code be combined with the runtime library under any "
               "licence: no copyleft applies to Lorebound. https://www.gnu.org/licenses/gcc-exception-3.1.html"]},
    {"name": "Inter (font)", "version": "", "license": "OFL-1.1", "url": "https://github.com/rsms/inter",
     "where": "website", "texts": [(TEXTS / "Inter-OFL.txt").read_text(encoding="utf-8")]},
    {"name": "JetBrains Mono (font)", "version": "", "license": "OFL-1.1", "url": "https://github.com/JetBrains/JetBrainsMono",
     "where": "website", "texts": [(TEXTS / "JetBrainsMono-OFL.txt").read_text(encoding="utf-8")]},
    {"name": "Silkscreen (font)", "version": "", "license": "OFL-1.1", "url": "https://github.com/googlefonts/silkscreen",
     "where": "website", "texts": [(TEXTS / "Silkscreen-OFL.txt").read_text(encoding="utf-8")]},
    {"name": "pixelfx effects", "version": "", "license": "MIT", "url": "",
     "where": "both apps (assets.blob: the in-game pixel effects)",
     "texts": ["MIT License (pixelfx skill). Copyright (c) the pixelfx contributors.\n\nPermission is hereby granted, free "
               "of charge, to any person obtaining a copy of this software and associated documentation files (the "
               "\"Software\"), to deal in the Software without restriction, including without limitation the rights to "
               "use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to "
               "permit persons to whom the Software is furnished to do so, subject to the following conditions:\n\nThe "
               "above copyright notice and this permission notice shall be included in all copies or substantial "
               "portions of the Software.\n\nTHE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR "
               "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR "
               "PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, "
               "DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR "
               "IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE."]},
    {"name": "SQLite", "version": "", "license": "Public domain", "url": "https://sqlite.org/copyright.html",
     "where": "bundled in lorebound-gui.exe (rusqlite); Python uses the stdlib sqlite3",
     "texts": ["SQLite is in the public domain. https://sqlite.org/copyright.html"]},
]


def lpc_art() -> list[dict]:
    """One summary entry for assets/lpc (per-file rows stay in its CREDITS.csv, ~5 MB) + the place tiles entry.
    The artist count uses installer/make_art_credits.authors() (aliases folded), the same list CREDITS-ART.txt prints."""
    import csv
    import importlib.util
    f = ROOT / "assets" / "lpc" / "CREDITS.csv"
    if not f.is_file():
        return []
    spec = importlib.util.spec_from_file_location("make_art_credits", ROOT / "installer" / "make_art_credits.py")
    mac = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mac)
    links = mac.HEADER[mac.HEADER.index("Licence texts:"):mac.HEADER.index("PLACE TILES")].rstrip()
    with f.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    added = sum(r["notes"].startswith("Lorebound:") for r in rows)
    parts = len(json.loads((ROOT / "assets" / "lpc" / "index.json").read_text(encoding="utf-8"))["parts"])
    return [{"name": "LPC character art (Liberated Pixel Cup)", "version": "commit 86a3719 (2026-11-20)",
             "license": "per file: CC0, CC-BY 3.0/4.0, OGA-BY 3.0/4.0, CC-BY-SA 3.0/4.0, OGA-SA 3.0, GPL 2.0/3.0",
             "url": "https://github.com/LiberatedPixelCup/Universal-LPC-Spritesheet-Character-Generator",
             "where": "assets/lpc (both apps), unencrypted and unmodified; NOT covered by BookRPG's own licence",
             "texts": [f"Sprites by {len(mac.authors())} LPC artists ({parts} credited parts; {len(rows)} credit rows "
                       f"covering every shipped sheet, {added} of them folder rows Lorebound added from the part "
                       "credits) from the Universal LPC Spritesheet Character Generator collection and OpenGameArt "
                       "LPC. Each file keeps its own licence(s); authors, licences and source URLs per file are in "
                       "assets/lpc/CREDITS.csv (installed at <install folder>\\assets\\lpc\\CREDITS.csv), and the "
                       "full artist list is in CREDITS-ART.txt. CC-BY / OGA-BY: credit the authors. CC-BY-SA / OGA-SA "
                       "/ GPL: modified versions are shared under the same licence, with no DRM. The apps that display "
                       "the art are a separate work (aggregation).\n\n" + links]}
            ] + ([{"name": "LPC place tiles (title / stage / scene view backdrops)", "version": "",
                   "license": "CC-BY-SA 3.0 / GPL 3.0 (LPC Base Assets; Sharm and Redshrike also OGA-BY 3.0); "
                              "CC-BY 3.0/4.0, OGA-BY 3.0, GPL 2.0/3.0 ([LPC] Dungeon Elements)",
                   "url": "https://opengameart.org/content/liberated-pixel-cup-lpc-base-assets-sprites-map-tiles",
                   "where": "assets/lpc/places (both apps), unencrypted; MODIFIED works (Lorebound tile compositions), "
                            "released under CC-BY-SA 3.0 / GPL 3.0; NOT covered by BookRPG's own licence",
                   "texts": [PLACES.read_text(encoding="utf-8")]}] if PLACES.is_file() else [])


PLACES = ROOT / "assets" / "lpc" / "places" / "CREDITS.txt"   # lpc-everywhere.md: tile maps composed from LPC packs


def main() -> None:
    groups = [("Runtimes, fonts and assets", FIXED), ("Desktop toolkit and runtimes", wx_and_runtimes()), ("Art", lpc_art()), ("Rust crates linked into lorebound-gui.exe", rust_crates()),
              ("Python packages (Python edition)", python_packages())]
    texts: dict[str, str] = {}
    lines = ["THIRD-PARTY NOTICES — Lorebound", "",
             "BookRPG: Lorebound is under the PolyForm Noncommercial License 1.0.0 (see LICENSE); its rules are under LICENSE-RULES.txt. They include or depend on the third-party components",
             "below, each under its own licence. Identical licence texts are printed once at the end ([T#]).",
             "MPL-2.0 components (e.g. certifi, option-ext) are used unmodified; their source is at the URL listed.", ""]
    for title, items in groups:
        lines += ["=" * 78, title, "=" * 78]
        for it in items:
            refs = []
            for t in it["texts"]:
                h = hashlib.sha256(t.strip().encode("utf-8")).hexdigest()
                if h not in texts:
                    texts[h] = t.strip()
                refs.append(f"T{list(texts).index(h) + 1}")
            where = f" — {it['where']}" if it.get("where") else ""
            ver = f" {it['version']}" if it["version"] else ""
            lines.append(f"- {it['name']}{ver}: {it['license']}{where}"
                         + (f"\n    {it['url']}" if it["url"] else "") + (f"\n    licence text: {', '.join(refs)}" if refs else ""))
        lines.append("")
    lines += ["=" * 78, "LICENCE TEXTS", "=" * 78]
    for i, t in enumerate(texts.values(), 1):
        lines += ["", f"----- [T{i}] " + "-" * 60, t]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    n = sum(len(g[1]) for g in groups)
    print(f"wrote {OUT} — {n} components, {len(texts)} distinct licence texts, {OUT.stat().st_size // 1024} KB")
    missing = [it["name"] for _, items in groups[3:] for it in items if not it["texts"]]
    if missing:
        print("no licence file found (licence named in metadata only):", ", ".join(missing))


if __name__ == "__main__":
    main()
