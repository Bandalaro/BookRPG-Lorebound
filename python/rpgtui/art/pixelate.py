"""Player assets: turn ANY image into house-style pixel art (docs/features/player-assets.md, "Conversion").

    pic = from_path(p) | from_url(u) | from_clipboard() | decode(bytes)   -> Picture (RGBA, oriented, pre-shrunk)
    asset = convert(pic_or_bytes, target)                                   -> dict (pixel-scene/1-style)
    path = pick_file()                                                      -> native Windows Open dialog | None

Asset = {"w", "h", "kind", "palette": ["#rrggbb"...], "rows": ["00ff..", ...], ["alt": Asset]}: each pixel is two
lowercase hex digits indexing palette, ".." = transparent. kind = the target. "item" carries its 16x16 "icon" as alt,
"background" its 96x48 "half" as alt. Sizes (HD art 2): hero 128x128, rig 64x96, item 32x32, background 384x192;
assets stored by older builds (64x64, 32x48, 16x16 + 8x8, 192x96) stay valid: every reader fits any size.

Pipeline after decoding is integer-only and twinned in rust/src/art/pixelate.rs (PNG vectors must match byte for byte):
  sprites:      alpha >= 128 is solid; no alpha -> border flood-fill removes the dominant border colour (tolerance);
                crop to content; fit (w-2)x(h-2) keeping aspect (1px for the outline); box filter (a cell is solid when
                >= half its box is); nearest colour of the fixed art palette (redmean-weighted distance); 1px OUT
                outline; hero/rig stand on the bottom row, item/icon centred.
  backgrounds:  alpha flattened onto OUT; centre crop to the target aspect (cover); box filter; median cut 32 colours.
Large images are pre-shrunk to PRE_MAX on the long side first: Pillow BOX here, an integer box in Rust -> may differ by
a few values (like JPEG decoders do). The STORED asset is the truth; both apps only ever draw stored assets.

Self-check (vectors + guards): python -m rpgtui.art.pixelate  (--write regenerates data/pixelate_vectors.json)
"""
from __future__ import annotations

import io
import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..items.bagart import PAL as _ART_HEX     # loaderart corner-art palette + bagart inventory ramps (56 colours)

ART = [(int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)) for c in _ART_HEX]
OUT = 0                                  # "#1a1220", the darkest art colour = outline / background flatten key
TARGETS = {"hero": (128, 128), "rig": (64, 96), "item": (32, 32), "icon": (16, 16), "background": (384, 192),
           "half": (96, 48)}
BACKDROPS = {"background", "half"}
STANDING = {"hero", "rig"}               # feet on the bottom row
ALT = {"item": "icon", "background": "half"}
ALPHA_CUT = 128
BG_TOL = 18000                           # redmean distance (~40 per channel) for background removal
BG_COLOURS = 32
PRE_MAX = 512
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
URL_TIMEOUT = 20
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")


@dataclass
class Picture:
    w: int
    h: int
    rgba: bytes


# ---------------------------------------------------------------------------------------------- decode / inputs
def _from_image(im) -> Picture:
    from PIL import Image, ImageOps
    if im.width * im.height > MAX_PIXELS:
        raise ValueError("image too large")
    im = ImageOps.exif_transpose(im).convert("RGBA")
    if max(im.size) > PRE_MAX:
        w, h = _pre_size(im.width, im.height)
        im = im.resize((w, h), Image.BOX)
    return Picture(im.width, im.height, im.tobytes())


def _pre_size(w: int, h: int) -> tuple[int, int]:
    m = max(w, h)
    return max(1, w * PRE_MAX // m), max(1, h * PRE_MAX // m)


def decode(data: bytes) -> Picture:
    from PIL import Image
    if len(data) > MAX_BYTES:
        raise ValueError("image over 10 MB")
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception as e:                               # noqa: BLE001 - any decoder failure is "not an image"
        raise ValueError(f"not a readable image ({e.__class__.__name__})") from None
    return _from_image(im)


def from_path(path) -> Picture:
    p = Path(str(path).strip().strip('"'))
    if p.stat().st_size > MAX_BYTES:
        raise ValueError("image over 10 MB")
    return decode(p.read_bytes())


def check_url(url: str) -> str:
    """-> host; raises ValueError unless an http(s) URL with a host."""
    u = urllib.parse.urlsplit(url.strip())
    if u.scheme.lower() not in ("http", "https") or not u.hostname:
        raise ValueError("only http(s) image links")
    return u.hostname.lower()


def content_type_ok(ct: str | None) -> bool:
    return (ct or "").split(";")[0].strip().lower().startswith("image/")


def read_capped(stream, cap: int = MAX_BYTES) -> bytes:
    buf = bytearray()
    while True:
        chunk = stream.read(65536)
        if not chunk:
            return bytes(buf)
        buf += chunk
        if len(buf) > cap:
            raise ValueError("image over 10 MB")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)                                # no file:/ftp:/data: hops
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def from_url(url: str) -> Picture:
    """Player-initiated download only: http(s), image/* content type, 10 MB cap (streamed), 20 s timeout."""
    check_url(url)
    op = urllib.request.build_opener(_SafeRedirect)
    req = urllib.request.Request(url.strip(), headers={"User-Agent": "Mozilla/5.0 (pixel importer)"})
    with op.open(req, timeout=URL_TIMEOUT) as r:
        if not content_type_ok(r.headers.get("Content-Type")):
            raise ValueError("that link is not an image")
        n = r.headers.get("Content-Length")
        if n and n.isdigit() and int(n) > MAX_BYTES:
            raise ValueError("image over 10 MB")
        return decode(read_capped(r))


def source_for_url(url: str) -> str:
    return "url:" + check_url(url)


def from_clipboard() -> Picture | None:
    """Clipboard image (or a copied image file) -> Picture; None when the clipboard holds no image."""
    from PIL import Image, ImageGrab
    got = ImageGrab.grabclipboard()
    if isinstance(got, Image.Image):
        return _from_image(got)
    if isinstance(got, list):
        for f in got:
            if str(f).lower().endswith(IMAGE_EXTS + (".bmp",)):
                return from_path(f)
    return None


def pick_file() -> str | None:
    """Native Windows Open-file dialog filtered to images (comdlg32 GetOpenFileNameW). Blocks; None if cancelled."""
    import ctypes
    import sys
    from ctypes import wintypes as wt
    if sys.platform != "win32":
        return None

    class OFN(ctypes.Structure):
        _fields_ = [("lStructSize", wt.DWORD), ("hwndOwner", wt.HWND), ("hInstance", wt.HINSTANCE),
                    ("lpstrFilter", ctypes.c_void_p), ("lpstrCustomFilter", wt.LPWSTR), ("nMaxCustFilter", wt.DWORD),
                    ("nFilterIndex", wt.DWORD), ("lpstrFile", ctypes.c_void_p), ("nMaxFile", wt.DWORD),
                    ("lpstrFileTitle", wt.LPWSTR), ("nMaxFileTitle", wt.DWORD), ("lpstrInitialDir", wt.LPCWSTR),
                    ("lpstrTitle", wt.LPCWSTR), ("Flags", wt.DWORD), ("nFileOffset", wt.WORD),
                    ("nFileExtension", wt.WORD), ("lpstrDefExt", wt.LPCWSTR), ("lCustData", wt.LPARAM),
                    ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wt.LPCWSTR), ("pvReserved", ctypes.c_void_p),
                    ("dwReserved", wt.DWORD), ("FlagsEx", wt.DWORD)]

    filt = "Images\0" + ";".join("*" + e for e in IMAGE_EXTS) + "\0All files\0*.*\0\0"
    fbuf = (ctypes.c_wchar * len(filt))(*filt)
    out = ctypes.create_unicode_buffer(1024)
    o = OFN()
    o.lStructSize = ctypes.sizeof(OFN)
    o.lpstrFilter = ctypes.addressof(fbuf)
    o.nFilterIndex = 1
    o.lpstrFile = ctypes.addressof(out)
    o.nMaxFile = 1024
    o.lpstrTitle = "Choose an image"
    o.Flags = 0x00080000 | 0x00001000 | 0x00000800 | 0x00000008   # EXPLORER | FILEMUSTEXIST | PATHMUSTEXIST | NOCHANGEDIR
    ok = ctypes.WinDLL("comdlg32").GetOpenFileNameW(ctypes.byref(o))
    return out.value if ok and out.value else None


# ---------------------------------------------------------------------------------------------- pure pipeline
def dist(p, q) -> int:
    """Redmean-weighted colour distance (squared), integers only."""
    rm = (p[0] + q[0]) >> 1
    dr, dg, db = p[0] - q[0], p[1] - q[1], p[2] - q[2]
    return (((512 + rm) * dr * dr) >> 8) + 4 * dg * dg + (((767 - rm) * db * db) >> 8)


def nearest(c, pal) -> int:
    best, bi = None, 0
    for i, q in enumerate(pal):
        d = dist(c, q)
        if best is None or d < best:
            best, bi = d, i
    return bi


def remove_bg(w: int, h: int, px: list) -> None:
    """px[i] = (r,g,b) or None. Clears the region joined to the border whose colour is near the dominant border
    colour (5-bit buckets, ties -> lowest bucket; key = rounded mean of that bucket)."""
    border = [i for i in range(w * h) if (i % w in (0, w - 1) or i // w in (0, h - 1)) and px[i] is not None]
    if not border:
        return
    cnt: dict[int, list] = {}
    for i in border:
        r, g, b = px[i]
        k = (r >> 3) << 10 | (g >> 3) << 5 | b >> 3
        cnt.setdefault(k, []).append(px[i])
    k = min(cnt, key=lambda k: (-len(cnt[k]), k))
    m = cnt[k]
    n = len(m)
    key = tuple((sum(c[j] for c in m) + n // 2) // n for j in range(3))
    near = [p is not None and dist(p, key) <= BG_TOL for p in px]
    stack = [i for i in border if near[i]]
    seen = bytearray(w * h)
    for i in stack:
        seen[i] = 1
    while stack:
        i = stack.pop()
        px[i] = None
        x, y = i % w, i // w
        for j, ok in ((i - 1, x > 0), (i + 1, x < w - 1), (i - w, y > 0), (i + w, y < h - 1)):
            if ok and not seen[j] and near[j]:
                seen[j] = 1
                stack.append(j)


def box(w: int, px: list, sx: int, sy: int, sw: int, sh: int, ow: int, oh: int, half: bool = True) -> list:
    """Integer box filter of the region (sx, sy, sw, sh) to ow x oh. A cell is solid when >= half its box is solid
    (any solid pixel when half=False); its colour = rounded mean of the solid pixels."""
    out = []
    for oy in range(oh):
        y0 = sy + oy * sh // oh
        y1 = max(y0 + 1, sy + (oy + 1) * sh // oh)
        for ox in range(ow):
            x0 = sx + ox * sw // ow
            x1 = max(x0 + 1, sx + (ox + 1) * sw // ow)
            n = r = g = b = 0
            for y in range(y0, y1):
                for p in px[y * w + x0:y * w + x1]:
                    if p is not None:
                        n += 1
                        r += p[0]
                        g += p[1]
                        b += p[2]
            tot = (y1 - y0) * (x1 - x0)
            out.append(((r + n // 2) // n, (g + n // 2) // n, (b + n // 2) // n) if n and (2 * n >= tot or not half) else None)
    return out


def fit(cw: int, ch: int, bw: int, bh: int) -> tuple[int, int]:
    """Largest cw:ch box inside bw x bh (rounded, >= 1)."""
    if cw * bh >= ch * bw:
        return bw, max(1, min(bh, (ch * bw + cw // 2) // cw))
    return max(1, min(bw, (cw * bh + ch // 2) // ch)), bh


def median_cut(cols: list, k: int = BG_COLOURS) -> list:
    """Deterministic median cut -> sorted unique palette (rgb tuples)."""
    boxes = [list(cols)]
    while len(boxes) < k:
        best, bi, bc = 0, -1, 0
        for i, b in enumerate(boxes):
            if len(b) < 2:
                continue
            for c in range(3):
                rng = max(p[c] for p in b) - min(p[c] for p in b)
                if rng > best:
                    best, bi, bc = rng, i, c
        if bi < 0:
            break
        b = sorted(boxes[bi], key=lambda p: (p[bc], p))
        m = len(b) // 2
        boxes[bi:bi + 1] = [b[:m], b[m:]]
    pal = set()
    for b in boxes:
        n = len(b)
        pal.add(tuple((sum(p[j] for p in b) + n // 2) // n for j in range(3)))
    return sorted(pal)


def _hex(c) -> str:
    return "#%02x%02x%02x" % c


def _pack(target: str, tw: int, th: int, idx: list, pal: list) -> dict:
    """idx = palette indices or None -> asset with only the used colours (palette order kept)."""
    used = sorted({i for i in idx if i is not None})
    re = {u: n for n, u in enumerate(used)}
    rows = ["".join(".." if i is None else "%02x" % re[i] for i in idx[y * tw:(y + 1) * tw]) for y in range(th)]
    return {"w": tw, "h": th, "kind": target, "palette": [_hex(pal[u]) for u in used], "rows": rows}


def convert_one(pic: Picture, target: str) -> dict:
    tw, th = TARGETS[target]
    w, h, raw = pic.w, pic.h, pic.rgba
    if target in BACKDROPS:
        k = ART[OUT]
        px = [((raw[i] * raw[i + 3] + k[0] * (255 - raw[i + 3])) // 255,
               (raw[i + 1] * raw[i + 3] + k[1] * (255 - raw[i + 3])) // 255,
               (raw[i + 2] * raw[i + 3] + k[2] * (255 - raw[i + 3])) // 255) for i in range(0, w * h * 4, 4)]
        if w * th > h * tw:
            cw, ch = max(1, h * tw // th), h
        else:
            cw, ch = w, max(1, w * th // tw)
        cols = box(w, px, (w - cw) // 2, (h - ch) // 2, cw, ch, tw, th)
        pal = median_cut(cols)
        memo: dict = {}
        idx = []
        for c in cols:
            if c not in memo:
                memo[c] = nearest(c, pal)
            idx.append(memo[c])
        return _pack(target, tw, th, idx, pal)
    alpha = any(raw[i] < 255 for i in range(3, len(raw), 4))
    px = [tuple(raw[i:i + 3]) if raw[i + 3] >= ALPHA_CUT else None for i in range(0, w * h * 4, 4)]
    if not alpha:
        remove_bg(w, h, px)
    solid = [i for i, p in enumerate(px) if p is not None]
    if not solid:
        raise ValueError("no picture left after removing the background")
    xs = [i % w for i in solid]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, solid[0] // w, solid[-1] // w + 1
    ow, oh = fit(x1 - x0, y1 - y0, tw - 2, th - 2)
    cells = box(w, px, x0, y0, x1 - x0, y1 - y0, ow, oh)
    if not any(cells):                                   # thin line art: keep any covered cell instead of vanishing
        cells = box(w, px, x0, y0, x1 - x0, y1 - y0, ow, oh, False)
    ox = 1 + (tw - 2 - ow) // 2
    oy = th - 1 - oh if target in STANDING else 1 + (th - 2 - oh) // 2
    idx: list = [None] * (tw * th)
    memo = {}
    for j, c in enumerate(cells):
        if c is not None:
            if c not in memo:
                memo[c] = nearest(c, ART)
            idx[(oy + j // ow) * tw + ox + j % ow] = memo[c]
    for i in range(tw * th):
        if idx[i] is None:
            x, y = i % tw, i // tw
            if any(ok and idx[j] is not None and idx[j] != -1 for j, ok in
                   ((i - 1, x > 0), (i + 1, x < tw - 1), (i - tw, y > 0), (i + tw, y < th - 1))):
                idx[i] = -1                              # marked: outline (not seen as solid by later cells)
    idx = [OUT if i == -1 else i for i in idx]
    return _pack(target, tw, th, idx, ART)


def convert(src, target: str) -> dict:
    """src = Picture or encoded image bytes. Adds the alt size for item (icon) and background (half)."""
    pic = src if isinstance(src, Picture) else decode(src)
    if target not in TARGETS:
        raise ValueError(f"unknown target {target!r}")
    a = convert_one(pic, target)
    if target in ALT:
        a["alt"] = convert_one(pic, ALT[target])
    return a


def dumps(asset: dict) -> str:
    """Canonical JSON (same bytes as rust serde_json::to_string)."""
    return json.dumps(asset, separators=(",", ":"))


# ---------------------------------------------------------------------------------------------- self-check
FIXTURES = Path(__file__).parent.parent / "data" / "pixelate_fixtures"
VECTORS = Path(__file__).parent.parent / "data" / "pixelate_vectors.json"
CASES = [("figure_white.png", "hero"), ("figure_white.png", "rig"), ("figure_white.png", "item"),
         ("sword_alpha.png", "item"), ("sword_alpha.png", "rig"), ("tiny.png", "item"), ("tiny.png", "hero"),
         ("palette_trns.png", "item"), ("grey.png", "rig"), ("exif_rot6.png", "rig"),
         ("scene.png", "background"), ("scene_tall.png", "background"), ("figure_white.png", "background")]


def _make_fixtures() -> None:
    """Synthetic PNG/JPEG/WebP/GIF fixtures (Pillow, no outside images)."""
    from PIL import Image, ImageDraw
    FIXTURES.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (40, 60), (250, 250, 248))           # a figure on a near-white backdrop
    d = ImageDraw.Draw(im)
    d.ellipse((14, 4, 26, 16), fill=(230, 180, 140))
    d.rectangle((12, 17, 28, 38), fill=(40, 70, 160))
    d.rectangle((13, 39, 19, 56), fill=(60, 40, 30))
    d.rectangle((21, 39, 27, 56), fill=(60, 40, 30))
    d.line((29, 20, 36, 8), fill=(200, 30, 40), width=2)
    im.save(FIXTURES / "figure_white.png")
    im.save(FIXTURES / "figure.jpg", quality=90)
    im.save(FIXTURES / "figure.webp", quality=90)
    im.convert("P").save(FIXTURES / "figure.gif")
    sw = Image.new("RGBA", (30, 30), (0, 0, 0, 0))             # a sword with real alpha + soft edge
    d = ImageDraw.Draw(sw)
    d.polygon([(4, 25), (22, 7), (25, 5), (23, 8), (6, 27)], fill=(200, 205, 220, 255))
    d.rectangle((3, 22, 9, 24), fill=(140, 100, 40, 255))
    d.line((2, 28, 6, 24), fill=(90, 50, 20, 120), width=2)
    sw.save(FIXTURES / "sword_alpha.png")
    t = Image.new("RGB", (5, 4), (0, 128, 0))                 # tiny: upscaling path
    t.putpixel((2, 1), (255, 220, 0))
    t.putpixel((1, 2), (255, 0, 0))
    t.save(FIXTURES / "tiny.png")
    p = Image.new("P", (12, 12), 0)                            # indexed PNG with tRNS transparency
    p.putpalette([0, 0, 0, 255, 0, 255, 30, 160, 90] + [0] * 759)
    d = ImageDraw.Draw(p)
    d.ellipse((1, 1, 10, 10), fill=2)
    d.rectangle((4, 4, 7, 7), fill=1)
    p.save(FIXTURES / "palette_trns.png", transparency=0)
    g = Image.new("L", (16, 24), 255)                          # greyscale
    ImageDraw.Draw(g).rectangle((4, 2, 11, 21), fill=60)
    g.save(FIXTURES / "grey.png")
    r = Image.new("RGB", (30, 20), (255, 255, 255))            # EXIF orientation 6: stored landscape, shown portrait
    ImageDraw.Draw(r).rectangle((2, 4, 24, 15), fill=(20, 120, 200))
    ImageDraw.Draw(r).rectangle((2, 4, 6, 15), fill=(200, 40, 40))
    ex = Image.Exif()
    ex[0x0112] = 6
    r.save(FIXTURES / "exif_rot6.png", exif=ex)
    s = Image.new("RGB", (120, 80))                            # scene: sky gradient, hills, a tower
    d = ImageDraw.Draw(s)
    for y in range(80):
        d.line((0, y, 119, y), fill=(40 + y, 60 + y, 160 - y))
    d.polygon([(0, 60), (40, 40), (80, 58), (119, 45), (119, 79), (0, 79)], fill=(40, 90, 40))
    d.rectangle((70, 20, 80, 55), fill=(90, 90, 100))
    d.ellipse((10, 8, 22, 20), fill=(250, 240, 200))
    s.save(FIXTURES / "scene.png")
    s.transpose(Image.Transpose.ROTATE_90).save(FIXTURES / "scene_tall.png")


def _vectors() -> dict:
    import hashlib
    out = []
    for f, t in CASES:
        a = convert((FIXTURES / f).read_bytes(), t)
        out.append({"file": f, "target": t, "sha256": hashlib.sha256(dumps(a).encode()).hexdigest(), "asset": a})
    return {"cases": out}


def _checks() -> None:
    assert len(ART) == 56 and min(range(len(ART)), key=lambda i: sum(ART[i])) == OUT
    assert dist((10, 20, 30), (10, 20, 30)) == 0 and dist((0, 0, 0), (255, 255, 255)) > dist((0, 0, 0), (9, 9, 9))
    assert nearest((26, 18, 32), ART) == OUT
    assert fit(40, 60, 62, 62) == (41, 62) and fit(60, 40, 14, 14) == (14, 9) and fit(1, 1000, 30, 46) == (1, 46)
    # bg removal: 6x6 white with a 2x2 red core; red survives, white goes; an inner white hole is kept
    W = (255, 255, 255)
    px = [W] * 36
    for i in (14, 15, 20, 21):
        px[i] = (200, 0, 0)
    remove_bg(6, 6, px)
    assert [i for i, p in enumerate(px) if p] == [14, 15, 20, 21]
    ring = [W] * 49
    for y in range(1, 6):
        for x in range(1, 6):
            if x in (1, 5) or y in (1, 5):
                ring[y * 7 + x] = (0, 0, 200)
    remove_bg(7, 7, ring)
    assert ring[24] == W and ring[0] is None
    # median cut is deterministic and caps the colour count
    cols = [(i * 7 % 256, i * 13 % 256, i * 29 % 256) for i in range(500)]
    assert median_cut(cols) == median_cut(list(reversed(cols))) and len(median_cut(cols)) == 32
    assert median_cut([(5, 5, 5)] * 10) == [(5, 5, 5)]
    # outline + aspect: tiny 5x4 into the 32x32 item box -> 30 wide content, outlined by OUT
    a = convert((FIXTURES / "tiny.png").read_bytes(), "item")
    assert a["w"] == 32 and len(a["rows"]) == 32 and a["palette"][0] == _HEX_OUT and "alt" in a
    assert a["alt"]["w"] == 16 and a["rows"][1] == ".." * 15 + "00" + "02" * 15 + "00"
    for cs in _vectors()["cases"]:                                  # outline: every edge of the art is OUT
        a = cs["asset"]
        if a["kind"] in BACKDROPS:
            continue
        o = a["palette"].index(_HEX_OUT)
        g = [[None if r[i:i + 2] == ".." else int(r[i:i + 2], 16) for i in range(0, len(r), 2)] for r in a["rows"]]
        for y in range(a["h"]):
            for x in range(a["w"]):
                nb = [g[y + dy][x + dx] if 0 <= x + dx < a["w"] and 0 <= y + dy < a["h"] else None
                      for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
                if g[y][x] is not None and g[y][x] != o:
                    assert None not in nb, (cs["file"], x, y)
    a = convert((FIXTURES / "exif_rot6.png").read_bytes(), "rig")
    solid = [r for r in a["rows"] if r.strip(".")]
    assert len(solid) > max(len(r.strip(".")) // 2 for r in solid), "EXIF rotation -> portrait"
    b = convert((FIXTURES / "scene.png").read_bytes(), "background")
    assert (b["w"], b["h"], b["alt"]["w"], b["alt"]["h"]) == (384, 192, 96, 48) and len(b["palette"]) <= 32
    assert ".." not in "".join(b["rows"])
    for f in ("figure.jpg", "figure.webp", "figure.gif"):            # decode smoke (lossy: values may differ)
        assert convert((FIXTURES / f).read_bytes(), "rig")["h"] == 96
    try:
        decode(b"not an image")
        raise AssertionError
    except ValueError:
        pass
    # URL guards (pure; no network)
    assert check_url("https://Example.com/a.png") == "example.com" and source_for_url("http://x.org/i") == "url:x.org"
    for bad in ("file:///c:/x.png", "ftp://h/x.png", "data:image/png;base64,AA", "javascript:alert(1)", "http://"):
        try:
            check_url(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    assert content_type_ok("image/png; charset=x") and content_type_ok("IMAGE/JPEG")
    assert not content_type_ok("text/html") and not content_type_ok(None)
    assert read_capped(io.BytesIO(b"x" * 100), 100) == b"x" * 100
    try:
        read_capped(io.BytesIO(b"x" * 101), 100)
        raise AssertionError
    except ValueError:
        pass
    h = _SafeRedirect()
    try:
        h.redirect_request(urllib.request.Request("http://a/"), None, 302, "", {}, "file:///etc/passwd")
        raise AssertionError
    except ValueError:
        pass


_HEX_OUT = _ART_HEX[OUT]

if __name__ == "__main__":
    import sys
    if "--write" in sys.argv:
        _make_fixtures()
        v = _vectors()
        if VECTORS.exists():                                          # keep assetlib's "library" vector
            v.update({k: x for k, x in json.loads(VECTORS.read_text(encoding="utf-8")).items() if k != "cases"})
        VECTORS.write_text(json.dumps(v, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {len(CASES)} cases -> {VECTORS}")
    _checks()
    want = json.loads(VECTORS.read_text(encoding="utf-8"))
    got = _vectors()
    assert len(want["cases"]) == len(got["cases"]), "case list changed: run --write"
    for w_, g_ in zip(want["cases"], got["cases"]):
        assert w_ == g_, (w_["file"], w_["target"])
    print(f"{len(got['cases'])} vectors match")
    print("pixelate ok")
