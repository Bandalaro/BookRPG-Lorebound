"""Build-time: write installer/CREDITS-ART.txt (LPC art credits) from assets/lpc/CREDITS.csv + the place tile packs,
and installer/LICENSE-WIZARD.txt = root LICENSE + LICENSE-RULES.txt + the credits (the setup's licence page).
UTF-8 with BOM: Inno Setup reads BOM-less .txt as ANSI. docs/legal/make_notices.py reuses authors()."""
import csv
import re
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
CSV = HERE.parent / "assets" / "lpc" / "CREDITS.csv"

HEADER = r"""LPC ART - CREDITS

BookRPG uses art from the Liberated Pixel Cup (LPC) community, installed in
  <install folder>\assets\lpc\
CHARACTERS (assets\lpc\spritesheets): the Universal LPC Spritesheet Character Generator
collection (commit 86a3719, 2026-11-20)
  https://github.com/LiberatedPixelCup/Universal-LPC-Spritesheet-Character-Generator
and the LPC art on OpenGameArt
  https://opengameart.org/content/lpc-collection
PLACES (assets\lpc\places, the title / stage / scene backdrops): tile maps BookRPG composed
from two OpenGameArt packs (credits below).

This art is NOT covered by BookRPG's own licence (LICENSE).
Each character file keeps its own licence(s), listed per file (authors, licences, source URLs) in
  <install folder>\assets\lpc\CREDITS.csv    (see also assets\lpc\LICENSE-ART.txt)

Licences used, and what they require:
  CC0                     public domain dedication: no conditions.
  CC-BY 3.0 / 4.0         credit the author(s), link the licence, note changes.
  OGA-BY 3.0 / 4.0        like CC-BY, without the anti-DRM clause: credit the author(s).
  CC-BY-SA 3.0 / 4.0      credit, and share any modified version under the same licence;
  OGA-SA 3.0              no technical measures (DRM) restricting the art.
  GPL 2.0 / 3.0           share any modified version under the same licence and offer
                          its source; the art files here are their own source.
BookRPG ships the character art unencrypted and unmodified, in its own folder. The place
pictures (assets\lpc\places\*.png) are MODIFIED works (tile compositions) and are released
under CC-BY-SA 3.0 / GPL 3.0 (share-alike), as their tiles require. The apps that display
the art are a separate work (aggregation), so these licences do not extend to them.
The generator's own code (GPL-3.0) is not part of BookRPG.

Licence texts:
  CC0 1.0        https://creativecommons.org/publicdomain/zero/1.0/
  CC-BY 3.0      https://creativecommons.org/licenses/by/3.0/
  CC-BY 4.0      https://creativecommons.org/licenses/by/4.0/
  CC-BY-SA 3.0   https://creativecommons.org/licenses/by-sa/3.0/
  CC-BY-SA 4.0   https://creativecommons.org/licenses/by-sa/4.0/
  OGA-BY 3.0     https://static.opengameart.org/OGA-BY-3.0.txt
  OGA-BY 4.0     https://opengameart.org/sites/default/files/archive/oga-by-40.txt
  OGA-SA 3.0     tag used by LPC for 17 files; OpenGameArt publishes no OGA-SA text. Every
                 such file is also CC-BY-SA 3.0 + GPL 2.0/3.0, and BookRPG follows those.
  GPL 2.0        https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
  GPL 3.0        https://www.gnu.org/licenses/gpl-3.0.html

PLACE TILES (assets\lpc\places; full text in assets\lpc\places\CREDITS.txt):
  Liberated Pixel Cup (LPC) Base Assets (sprites & map tiles) - CC-BY-SA 3.0, GPL 3.0
    https://opengameart.org/content/liberated-pixel-cup-lpc-base-assets-sprites-map-tiles
    Lanea Zimmerman (Sharm), Stephen Challener (Redshrike) - also OGA-BY 3.0 -
    Daniel Armstrong (HughSpectrum), Charles Sanchez (CharlesGabriel), Manuel Riecke (MrBeast)
  [LPC] Dungeon Elements - CC-BY 3.0/4.0, OGA-BY 3.0, GPL 2.0/3.0
    https://opengameart.org/content/lpc-dungeon-elements
    Sharm (graphic artist), William.Thompsonj (contributor)
"""


# Known spellings of one person in LPC's CREDITS.csv -> the one we print (typos, an e-mail used as a name).
ALIASES = {"william.thomsponj": "William.Thompsonj", "drjamgo@hotmail.com": "Dr. Jamgo"}


def authors() -> list[str]:
    """Unique artists, each person once: drop notes after ';' ("ElizaWy; walk and down by …"), fix known typos,
    fold "Name", "Handle" and "Name (Handle)" into the "Name (Handle)" form, drop bare e-mail addresses."""
    raw: list[str] = []
    with CSV.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            for a in row["authors"].split(","):
                a = a.split(";")[0].strip()
                a = ALIASES.get(a.casefold(), a)
                if a and a != "??" and "@" not in a:
                    raw.append(a)
    full: dict[str, str] = {}                 # name or handle (casefolded) -> "Name (Handle)"
    for a in raw:
        m = re.fullmatch(r"(.+?)\s*\((.+)\)", a)
        if m:
            full.setdefault(m.group(1).strip().casefold(), a)
            full.setdefault(m.group(2).strip().casefold(), a)
    seen: dict[str, str] = {}
    for a in raw:
        c = full.get(a.casefold(), a)
        seen.setdefault(c.casefold(), c)       # one spelling per person
    return sorted(seen.values(), key=str.casefold)


def main() -> None:
    names = authors()
    credits = HEADER + f"\nCHARACTER ARTISTS ({len(names)}), as credited in CREDITS.csv:\n" + "".join(f"  {n}\n" for n in names)
    (HERE / "CREDITS-ART.txt").write_text(credits, encoding="utf-8-sig")
    lic = (HERE.parent / "LICENSE").read_text(encoding="utf-8-sig")  # root LICENSE = the setup licence page
    rules = (HERE.parent / "LICENSE-RULES.txt").read_text(encoding="utf-8-sig")   # the sealed rules inside every app
    sep = "\n" + "=" * 72 + "\n\n"
    (HERE / "LICENSE-WIZARD.txt").write_text(lic.rstrip() + "\n" + sep + rules.rstrip() + "\n" + sep + credits, encoding="utf-8-sig")
    print(f"CREDITS-ART.txt: {len(names)} artists")


if __name__ == "__main__":
    main()
