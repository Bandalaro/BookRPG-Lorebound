"""Import the LPC art library into Lorebound's shipped art tree (docs/features/lpc-art.md, stage 1). Authoring only.

    python assets/pixel/lpc/import_lpc.py [LPC_CHECKOUT] [--no-copy]
    python assets/pixel/lpc/import_lpc.py --credits     (no re-import: fill CREDITS.csv gaps, rewrite LICENSE-ART.txt)

LPC_CHECKOUT = a checkout of LiberatedPixelCup/Universal-LPC-Spritesheet-Character-Generator (default D:\\_vendor\\lpc).
We take the ART and its metadata only; the generator's GPL code is never copied.

Writes assets/lpc/ (repo root; shipped UNENCRYPTED, shared by both apps):
  spritesheets/**.png   every sheet, byte for byte ("ship everything", user 2026-11-23)
  index.json            parts: id, category, name, type, layers [{z, paths per body type, anim override}],
                        animations, colour scheme (palette recolour or pre-coloured variants), tags, credits
  palettes.json         material -> {base, default, schemes: {scheme: {ramp name: [6 hex]}}}
  CREDITS.csv           LPC's per-file authors / licences / urls (shipped: licence obligation)
  LICENSE-ART.txt       what licences cover this tree and what they require
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "assets" / "lpc"
BODY_TYPES = ("male", "female", "muscular", "pregnant", "teen", "child")
# docs/features/lpc-format.md 1.3: the standard sheet's row folders, the animation names that enable each, y offset
ROWS = [("spellcast", ("spellcast",), 0), ("thrust", ("thrust", "watering"), 256), ("walk", ("walk",), 512),
        ("slash", ("slash",), 768), ("shoot", ("shoot",), 1024), ("hurt", ("hurt",), 1280), ("climb", ("climb",), 1344),
        ("idle", ("idle",), 1408), ("jump", ("jump",), 1664), ("sit", ("sit",), 1920), ("emote", ("emote",), 2176),
        ("run", ("run",), 2432), ("combat_idle", ("combat",), 2688), ("backslash", ("1h_slash", "1h_backslash"), 2944),
        ("halfslash", ("1h_halfslash",), 3200)]
DEFAULT_ANIMS = ["spellcast", "thrust", "walk", "slash", "shoot", "hurt", "watering"]
WORD = re.compile(r"[a-z]+")


def tags_of(*texts: str) -> list[str]:
    out: list[str] = []
    for t in texts:
        for w in WORD.findall(str(t).lower().replace("_", " ")):
            if len(w) > 1 and w not in out:
                out.append(w)
    return out


def _channels(rec: dict) -> list[dict]:
    """One channel object, or color_1, color_2 ... stopping at the first gap (lpc-format.md 3.2)."""
    if "material" in rec:
        return [rec]
    out, n = [], 1
    while isinstance(rec.get(f"color_{n}"), dict):
        out.append(rec[f"color_{n}"])
        n += 1
    return out


def parts(src: Path) -> list[dict]:
    out = []
    for p in sorted((src / "sheet_definitions").rglob("*.json")):
        if p.name.startswith("meta_"):
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("ignore"):
            continue
        rel = p.relative_to(src / "sheet_definitions").with_suffix("").as_posix()
        layers = []
        n = 1
        while isinstance(d.get(f"layer_{n}"), dict):   # layer_1, layer_2 ... stopping at the first missing number
            lay = d[f"layer_{n}"]
            n += 1
            layers.append({"z": lay.get("zPos", 0), "anim": lay.get("custom_animation"),
                           "paths": {b: lay[b] for b in BODY_TYPES if isinstance(lay.get(b), str)},
                           "mask": bool(lay.get("is_mask"))})
        rec = d.get("recolors") or {}
        out.append({
            "id": rel,
            "item": p.stem,
            "category": rel.split("/", 1)[0],
            "name": d.get("name", rel.rsplit("/", 1)[-1]),
            "type": d.get("type_name", ""),
            "priority": d.get("priority", 0),
            "layers": layers,
            "animations": d.get("animations") or DEFAULT_ANIMS,
            "rows": [f for f, names, _ in ROWS if set(names) & set(d.get("animations") or DEFAULT_ANIMS)],
            "replace_in_path": d.get("replace_in_path") or {},
            # colour channels: one per independently recoloured region (an axe = metal head + wood handle); each
            # names its material, an optional base-ramp override and the palette schemes it may use
            "recolor": [{"material": c["material"], "base": c.get("base", ""), "palettes": c.get("palettes", []),
                         "label": c.get("label", ""), "type": c.get("type_name", ""), "source": c.get("source") or []}
                        for c in _channels(rec)] if rec else [],
            "variants": d.get("variants") or [],
            "match_body_color": bool(d.get("match_body_color")),
            "tags": tags_of(rel, d.get("name", ""), d.get("type_name", "")),
            "credits": d.get("credits", []),
        })
    return out


def palettes(src: Path) -> dict:
    out: dict = {}
    for mdir in sorted(p for p in (src / "palette_definitions").iterdir() if p.is_dir()):
        meta = mdir / f"meta_{mdir.name}.json"
        m = json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else {}
        schemes = {}
        for f in sorted(mdir.glob("*.json")):
            if f.name.startswith("meta_"):
                continue
            scheme = f.stem.split("_", 1)[1] if "_" in f.stem else f.stem   # hair_ulpc -> ulpc
            schemes[scheme] = json.loads(f.read_text(encoding="utf-8"))
        out[mdir.name] = {"base": m.get("base", ""), "default": m.get("default", ""), "schemes": schemes}
    return out


def _bases(path: str, rip: dict) -> list[str]:
    """A base path with ${type} templates expanded with every replace_in_path value (lpc-format.md 1.4)."""
    if "${" not in path:
        return [path]
    out = [path]
    for key, table in rip.items():
        out = [b.replace("${" + key + "}", v) for b in out for v in sorted(set(table.values()))] if any(
            "${" + key + "}" in b for b in out) else out
    return out


def candidates(p: dict, lay: dict, base: str) -> list[str]:
    """Sheet files that may exist for one layer + body type (lpc-format.md 1.2, 1.5, 1.6)."""
    recolour = bool(p["recolor"])
    vs = [v.replace(" ", "_") for v in p["variants"]]
    if lay["anim"]:   # custom-animation layer: no row folder
        return [f"{base}.png"] if recolour else [f"{base}{v}.png" for v in vs]
    return [f"{base}{f}.png" for f in p["rows"]] if recolour else [f"{base}{f}/{v}.png" for f in p["rows"] for v in vs]


def check(index: list[dict], pal: dict, sheets: Path) -> list[str]:
    """A layer + body type resolves when at least one candidate sheet exists (a missing row = a transparent row).
    Pairs with none are marked in the part's `broken` list: the apps never offer that part for that body type."""
    problems = []
    for p in index:
        broken = set()
        for lay in p["layers"]:
            for b, path in lay["paths"].items():
                if not any((sheets / c).is_file() for base in _bases(path, p["replace_in_path"])
                           for c in candidates(p, lay, base)):
                    broken.add(b)
                    problems.append(f"{p['id']}: no sheets for {b} at {path}")
        p["broken"] = sorted(broken)
        for r in p["recolor"]:
            if r["material"] not in pal:
                problems.append(f"{p['id']}: unknown material {r['material']}")
    return problems


SOURCE_PIN = "commit 86a3719ee4a7e2e9fb27c7c152e29a741d3e930a (2026-11-20), imported 2026-11-23"   # update on re-import

LICENSE_LINKS = """Licence texts:
  CC0 1.0        https://creativecommons.org/publicdomain/zero/1.0/
  CC-BY 3.0      https://creativecommons.org/licenses/by/3.0/
  CC-BY 4.0      https://creativecommons.org/licenses/by/4.0/
  CC-BY-SA 3.0   https://creativecommons.org/licenses/by-sa/3.0/
  CC-BY-SA 4.0   https://creativecommons.org/licenses/by-sa/4.0/
  OGA-BY 3.0     https://static.opengameart.org/OGA-BY-3.0.txt
  OGA-BY 4.0     https://opengameart.org/sites/default/files/archive/oga-by-40.txt
  OGA-SA 3.0     tag used by LPC for 17 files; OpenGameArt publishes no OGA-SA text. Every such file is also
                 CC-BY-SA 3.0 + GPL 2.0/3.0, and Lorebound follows those.
  GPL 2.0        https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
  GPL 3.0        https://www.gnu.org/licenses/gpl-3.0.html
"""

LICENSE_ART = f"""LPC art (assets/lpc/) — NOT covered by Lorebound's MIT licence

Lorebound uses art from the Liberated Pixel Cup (LPC) community.
Characters (spritesheets/): the Universal LPC Spritesheet Character Generator collection
  https://github.com/LiberatedPixelCup/Universal-LPC-Spritesheet-Character-Generator
  ({SOURCE_PIN}).
Places (places/*.png): Lorebound compositions of the OpenGameArt packs "LPC Base Assets" and "[LPC] Dungeon
  Elements"; their credits and licences are in places/CREDITS.txt.

Each character file carries its own licence(s) — CC0, CC-BY 3.0/4.0, OGA-BY 3.0/4.0, CC-BY-SA 3.0/4.0, OGA-SA 3.0,
GPL 2.0/3.0 — listed per file in CREDITS.csv (authors, licences, source URLs). Rows whose notes start with
"Lorebound:" were added for sheet folders the generator's CSV does not list, from the part credits in index.json
(folders no part uses take the closest related credits; each row's note says which).
Lorebound uses the art under those licences:
  - every author is credited (CREDITS.csv here, CREDITS-ART.txt, THIRD_PARTY_NOTICES.txt, the in-app Credits screen);
  - the character sheets ship unencrypted and unmodified in this folder; any recolour or edit we distribute of a
    CC-BY-SA or GPL file is released under that same licence;
  - places/*.png are MODIFIED works (tile compositions): released under CC-BY-SA 3.0 / GPL 3.0 (share-alike), with
    the dungeon props also under CC-BY 3.0/4.0, OGA-BY 3.0, GPL 2.0/3.0 as their pack allows;
  - the generator's own code (GPL-3.0) is not part of Lorebound.

{LICENSE_LINKS}"""


def fill_credits(index: list[dict], out: Path = OUT) -> int:
    """Append a `<dir>/*.png` row to CREDITS.csv for every folder of shipped sheets that LPC's own CSV does not
    credit. Source, in order: the longest index.json part-credit `file` prefix; an ALIAS (upstream folders no sheet
    definition uses: off-hand weapons, the eye expressions, the narrow slit visor); else the credits of the nearest
    ancestor folder. Idempotent. Returns the rows added; any sheet still uncredited fails rpgtui.art.lpc.check."""
    import csv
    sys.path.insert(0, str(ROOT / "python"))
    from rpgtui.art import lpc
    alias = {"eyes/human": "head/faces", "weapon/magic/diamond_off": "weapon/magic/diamond",
             "weapon/magic/gnarled_off": "weapon/magic/gnarled", "weapon/magic/loop_off": "weapon/magic/loop",
             "weapon/polearm/spear_off": "weapon/polearm/spear", "hat/visor/slit_narrow": "hat/visor/slit"}
    with (out / "CREDITS.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    src: dict[str, list[dict]] = {}   # credit key (path without .png) -> [{notes, authors, licenses, urls} as lists]
    for r in rows:
        src.setdefault(r["filename"].removesuffix(".png"), []).append(
            {k: [x.strip() for x in r[k].split(",") if x.strip()] for k in ("authors", "licenses", "urls")})
    parts: dict[str, list[dict]] = {}
    for p in index:
        for c in p["credits"]:
            parts.setdefault(c["file"].rstrip("/"), []).append(c)

    def under(table: dict, d: str) -> list[dict]:
        return [c for k, cs in table.items() if k == d or k.startswith(d + "/") for c in cs]

    dirs = sorted({rel.rsplit("/", 1)[0] for rel in lpc.uncredited()})
    new = []
    for d in dirs:
        segs = d.split("/")
        anc = ["/".join(segs[:i]) for i in range(len(segs), 0, -1)]
        how, cs = "", []
        k = next((a for a in anc if a in parts), None)
        if k:
            how, cs = f"index.json part credits for {k}", parts[k]
        else:
            a = next((a for a in anc if a in alias), None)
            if a:
                t = alias[a]
                how, cs = f"the credits of {t} (same art, a folder no part uses)", under(parts, t) + under(src, t)
            else:
                for a in anc[1:]:
                    cs = under(parts, a) + under(src, a)
                    if cs:
                        how = f"the credits of the nearest credited folder {a}"
                        break
        if not cs:
            continue
        merged = {k: list(dict.fromkeys(x for c in cs for x in c.get(k, []))) for k in ("authors", "licenses", "urls")}
        new.append({"filename": f"{d}/*.png", "notes": f"Lorebound: no row in the generator's CSV; credited from {how}",
                    **{k: ",".join(v) for k, v in merged.items()}})
    if new:
        with (out / "CREDITS.csv").open("a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["filename", "notes", "authors", "licenses", "urls"], quoting=csv.QUOTE_ALL,
                               lineterminator="\n")
            w.writerows(new)
    return len(new)


def main() -> None:
    if "--credits" in sys.argv:   # no re-import: just fill CREDITS.csv gaps + rewrite LICENSE-ART.txt
        index = json.loads((OUT / "index.json").read_text(encoding="utf-8"))["parts"]
        (OUT / "LICENSE-ART.txt").write_text(LICENSE_ART, encoding="utf-8")
        print(f"CREDITS.csv: added {fill_credits(index)} folder rows")
        return
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    src = Path(args[0]) if args else Path(r"D:\_vendor\lpc")
    if not (src / "sheet_definitions").is_dir():
        sys.exit(f"not an LPC checkout: {src}")
    OUT.mkdir(parents=True, exist_ok=True)
    if "--no-copy" not in sys.argv:
        dst = OUT / "spritesheets"
        n = 0
        for f in (src / "spritesheets").rglob("*.png"):
            t = dst / f.relative_to(src / "spritesheets")
            if t.is_file() and t.stat().st_size == f.stat().st_size:
                continue
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, t)
            n += 1
        print(f"copied {n} new/changed sheets")
    index, pal = parts(src), palettes(src)
    problems = check(index, pal, OUT / "spritesheets")
    (OUT / "index.json").write_text(json.dumps({"source": "Universal-LPC-Spritesheet-Character-Generator",
                                                "body_types": BODY_TYPES, "parts": index},
                                               ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    (OUT / "palettes.json").write_text(json.dumps(pal, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    shutil.copy2(src / "CREDITS.csv", OUT / "CREDITS.csv")
    (OUT / "LICENSE-ART.txt").write_text(LICENSE_ART, encoding="utf-8")
    print(f"CREDITS.csv: added {fill_credits(index)} folder rows (sheets the generator's CSV does not list)")
    cats: dict[str, int] = {}
    for p in index:
        cats[p["category"]] = cats.get(p["category"], 0) + 1
    print(f"parts {len(index)} {cats}; materials {len(pal)}; problems {len(problems)}")
    for x in problems[:15]:
        print("  ", x)


if __name__ == "__main__":
    main()
