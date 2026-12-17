"""Face generator: words -> face spec -> pixels on any LPC head frame. No face sheets needed.

    python spritegen/face.py extract                        measure eye boxes -> spritegen/face_anchors.json
    python spritegen/face.py "one-eyed, glowing green eyes"  -> spritegen/out/faces.png preview
    python spritegen/face.py check                          self-check

Where are the eyes? LPC paints them into the head sheets, and the head bobs per frame. The `face_closed` expression
overlay changes exactly the eye pixels, so (head + face_closed) minus (head) = the eye boxes of every frame. We
measure that once per human head x body type and save it. Any face feature is then drawn
relative to the eye boxes of the frame: nothing is a pre-drawn sheet.
Features are drawn between the head (z 100) and the hair (z 120), so hair and hats still cover them.
Eye sides are the character's own: "left" = the character's left eye (screen right when facing down).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "python"))
import weapon as W  # noqa: E402  (colour ramps from words)
from rpgtui.art import lpc  # noqa: E402

ANCHORS = HERE / "face_anchors.json"
# every head LPC paints faces for (face_closed's own head table); other species fall back to heads_human_male
HEADS = ("heads_human_male", "heads_human_male_small", "heads_human_male_plump", "heads_human_male_gaunt",
         "heads_human_female", "heads_human_female_small", "heads_human_male_elderly", "heads_human_female_elderly",
         "heads_human_elderly_small")
FACE_Z = 104          # above head (100) / wrinkles (102), below eyes overlays (105+), hair (120) and hats
WHITE_MIN = 700       # r+g+b above this = the white of the eye, kept when recolouring the iris


# ---------------------------------------------------------------- extraction

def _cols(spec: dict, row: str) -> int:
    for _, rel, _, n in lpc.layers(spec, row):
        s = lpc._sheet(rel)
        if s:
            return s[0] // n
    return 0


def _boxes(pts: list) -> list:
    """Split the changed pixels into eyes (clusters split by an x gap) -> [[x0, y0, x1, y1], ...] left to right."""
    xs = sorted({x for x, _ in pts})
    groups, cur = [], [xs[0]]
    for x in xs[1:]:
        if x - cur[-1] > 1:
            groups.append(cur)
            cur = []
        cur.append(x)
    groups.append(cur)
    out = []
    for g in groups:
        ys = [y for x, y in pts if g[0] <= x <= g[-1]]
        out.append([g[0], min(ys), g[-1], max(ys)])
    return out


BODIES = ("male", "female", "muscular", "teen", "pregnant")


def extract() -> dict:
    """{"head/body_type": {row: [dir][col] -> [[x0, y0, x1, y1], ...] screen left to right, or []}}
    (the same head sits at a different height on each body type)."""
    res = {}
    for head, bt in ((h, b) for h in HEADS for b in BODIES):
        if bt not in lpc.part(head)["layers"][0]["paths"]:
            continue
        base = {"body_type": bt, "parts": [{"item": "body", "color": "light"}, {"item": head}]}
        shut = {"body_type": bt, "parts": base["parts"] + [{"item": "face_closed"}]}
        rows = {}
        for row in lpc.ROW_Y:
            n = _cols(base, row)
            dirs = [lpc.DIRS[0]] if row in lpc.ONE_ROW else lpc.DIRS
            rows[row] = []
            for d in dirs:
                line = []
                for c in range(n):
                    a, b = lpc.frame(base, row, d, c), lpc.frame(shut, row, d, c)
                    pts = [(x, y) for y in range(64) for x in range(64) if a[y][x] != b[y][x]]
                    line.append(_boxes(pts) if pts else [])
                rows[row].append(line)
        res[f"{head}/{bt}"] = rows
    ANCHORS.write_text(json.dumps(res, separators=(",", ":")), encoding="utf-8")
    return res


_CACHE: dict = {}


def anchors() -> dict:
    if "a" not in _CACHE:
        _CACHE["a"] = json.loads(ANCHORS.read_text(encoding="utf-8"))
    return _CACHE["a"]


def group_of(body: dict) -> str:
    """"head/body_type" for the spec's head on its body; other species fall back to the human male head.
    ponytail: non-human heads use human eye boxes; measure their own when one looks off."""
    g = next((s["item"] for s in body.get("parts", []) if s["item"] in HEADS), HEADS[0])
    key = f'{g}/{body.get("body_type", "male")}'
    return key if key in anchors() else f"{g}/male"


def eyes(group: str, row: str, direction: str, col: int) -> dict:
    """{"left": box, "right": box} for the character's own eyes visible in this frame (box = [x0, y0, x1, y1])."""
    rows = anchors()[group].get(row)
    if not rows:
        return {}
    line = rows[0] if len(rows) == 1 else rows[lpc.DIRS.index(direction)]
    boxes = line[col] if col < len(line) else []
    if direction == "down" and len(boxes) == 2:
        return {"right": boxes[0], "left": boxes[1]}
    if len(boxes) == 1 and direction in ("left", "right"):
        return {direction: boxes[0]}          # facing left shows the left eye (checked against LPC's own eyepatch)
    return {}


# ---------------------------------------------------------------- words -> spec

COLOURS = tuple(W.NAMED) + ("gold", "silver", "amber", "violet", "hazel")
EXTRA = {"amber": "#e0a030", "violet": "#9a5ad8", "hazel": "#8a6a3a", "silver": "#c8ccd4", "gold": "#e6b832"}


def parse(text: str) -> dict:
    """Face words -> {"eyes": {"left": {...}, "right": {...}}, "scar": [sides], "wrinkles": bool, "report": [...]}.
    Per eye: "state" open | shut | patch, optional "color" (a ramp key) and "glow"."""
    t = " " + text.lower().replace("-", " ") + " "
    eye = {"left": {"state": "open"}, "right": {"state": "open"}}
    spec = {"eyes": eye, "scar": [], "wrinkles": False, "report": []}

    def side(near: str) -> list:
        m = re.search(r"\b(?P<a>left|right)\b[^,.;]{0,24}(?:" + near + r")|(?:" + near + r")[^,.;]{0,24}\b(?P<b>left|right)\b", t)
        return [m.group("a") or m.group("b")] if m else []

    if re.search(r"\beye ?patch|\bpatch over\b", t):
        for s in side(r"eye ?patch|patch") or ["left"]:
            eye[s]["state"] = "patch"
        spec["report"].append("eyepatch")
    if re.search(r"\b(one eyed|one eye|missing (an |one |the |left |right )?eye|lost (an |one |his |her |their )?eye)", t):
        s = (side(r"eye") or ["left"])[0]
        if eye[s]["state"] == "open" and all(e["state"] == "open" for e in eye.values()):
            eye[s]["state"] = "shut"
            eye[s]["scar"] = True
        spec["report"].append("one-eyed")
    if re.search(r"\bblind\b", t):
        for e in eye.values():
            if e["state"] == "open":
                e["color"], e["milky"] = "#d8dce0", True
        spec["report"].append("blind")
    m = re.search(r"\b(glowing |burning |shining )?(" + "|".join(sorted(COLOURS, key=len, reverse=True)) +
                  r")(?: glowing| burning)? eyes?\b", t)
    if m:
        key = EXTRA.get(m.group(2), m.group(2))
        glow = bool(m.group(1)) or bool(re.search(r"\b(glowing|burning|shining)\b", t))
        for e in eye.values():
            if e["state"] == "open":
                e["color"] = key
                e["glow"] = glow
        spec["report"].append(("glowing " if glow else "") + m.group(2) + " eyes")
    elif re.search(r"\bglowing eyes?\b", t):
        for e in eye.values():
            if e["state"] == "open":
                e["color"], e["glow"] = "#ffe066", True
        spec["report"].append("glowing eyes")
    if re.search(r"\bscar(red|s)?\b", t) and not any(e.get("scar") for e in eye.values()):
        spec["scar"] = side(r"scar\w*") or ["right"]
        spec["report"].append("scar")
    if re.search(r"\b(old|elderly|aged|wrinkled|wrinkly|haggy|hag|crone|ancient|grizzled)\b", t):
        spec["wrinkles"] = True
        spec["report"].append("wrinkles")
    return spec


# ---------------------------------------------------------------- drawing

def _skin(body: dict) -> list:
    return lpc.ramp("body", lpc.skin_key(lpc.selections(body)) or "light") or lpc.ramp("body", "light")


def _line(px: dict, x0: int, y0: int, x1: int, y1: int, c: tuple, mask) -> None:
    n = max(abs(x1 - x0), abs(y1 - y0), 1)
    for i in range(n + 1):
        x, y = round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n)
        if mask(x, y):
            px[(x, y)] = c


def features(spec: dict, body: dict, base: list, row: str, direction: str, col: int,
             sk: list | None = None) -> tuple[dict, dict]:
    """(face pixels drawn under the hair, glow pixels drawn over everything) for one 64 px frame.
    base = the frame's head layers only (so we know where skin is); sk = the skin ramp (default: the body's LPC key)."""
    box = eyes(group_of(body), row, direction, col)
    sk = sk or _skin(body)
    on = lambda x, y: 0 <= x < 64 and 0 <= y < 64 and base[y][x][3]          # noqa: E731
    px, glow = {}, {}
    for s, b in box.items():
        e = spec["eyes"][s]
        x0, y0, x1, y1 = b
        cells = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if base[y][x][3]]
        eye_px = [(x, y) for (x, y) in cells if base[y][x][:3] not in sk]
        if e["state"] == "shut":                              # skin over the whole eye, a sunken lid line
            for (x, y) in cells:
                if y > y0:
                    px[(x, y)] = (*sk[3], 255)
            mid = (y0 + y1 + 1) // 2
            _line(px, x0, mid, x1, mid + 1, (*sk[2], 255), on)
        elif e["state"] == "patch":                           # a dark oval over the eye + a strap toward the crown
            lea = W.ramp("leather")
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            rx, ry = (x1 - x0) / 2 + 0.9, (y1 - y0) / 2 + 0.6
            for y in range(y0 - 1, y1 + 2):
                for x in range(x0 - 1, x1 + 2):
                    d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                    if d <= 1.0 and on(x, y):
                        px[(x, y)] = (*(lea[0] if d > 0.6 else lea[1] if y > cy else lea[2]), 255)
            out = 1 if (s == "left") == (direction != "right") else -1     # the strap runs to the outer temple
            ex = x1 + 1 if out > 0 else x0 - 1
            if direction == "down":
                _line(px, ex, y0 + 1, ex + 4 * out, y0 - 5, (*lea[0], 255), on)
            else:                                             # side view: strap runs back across the head
                back = 1 if direction == "left" else -1
                _line(px, ex if back > 0 else x0 - 1, y0, (x1 if back > 0 else x0) + 9 * back, y0 - 3, (*lea[0], 255), on)
        else:
            if e.get("color"):                                # recolour the iris; keep the white and the outline
                r = W.ramp(e["color"])
                iris = sorted({base[y][x][:3] for (x, y) in eye_px if sum(base[y][x][:3]) < WHITE_MIN}, key=sum)
                to = {c: r[min(5, 1 + i * 2)] for i, c in enumerate(iris)}
                if e.get("glow"):                             # the whole eye lights up: white -> brightest shade
                    to = {c: r[min(5, 3 + i)] for i, c in enumerate(iris)}
                for (x, y) in eye_px:
                    c = base[y][x][:3]
                    if c in to:
                        px[(x, y)] = (*to[c], 255)
                    elif e.get("milky") or e.get("glow"):
                        px[(x, y)] = (*(r[5] if e.get("glow") else r[4]), 255)
                if e.get("glow"):                             # a thin halo that breathes with the frame
                    a = (60, 95, 130, 95)[col % 4]
                    for (x, y) in eye_px:
                        for dx, dy in ((1, 0), (-1, 0)):
                            q = (x + dx, y + dy)
                            if q not in eye_px and q not in glow:
                                glow[q] = (*r[4], a)
        if e.get("scar") or s in spec["scar"]:                # a pale slash through the brow, eye and cheek
            c = (*sk[1], 255) if e["state"] == "shut" else (*sk[2], 255)
            _line(px, x0 + 1, y0 - 3, x1 - 1, y1 + 3, c, on)
        if spec["wrinkles"] and e["state"] != "patch":        # crow's feet at the outer corner, a line under the eye
            out = 1 if (s == "left") == (direction != "right") else -1
            if direction != "down":
                out = 1 if direction == "right" else -1
            ex = x1 + 1 if out > 0 else x0 - 1
            for dy in (-1, 1):
                if on(ex, y0 + 2 + dy) and (ex, y0 + 2 + dy) not in px:
                    px[(ex, y0 + 2 + dy)] = (*sk[2], 255)
            _line(px, x0 + 1, y1 + 1, x1 - 1, y1 + 1, (*sk[2], 255), lambda x, y: on(x, y) and (x, y) not in px)
    return px, glow


def frame(body: dict, spec: dict, row: str = "walk", direction: str = "down", col: int = 0) -> list:
    """A 64 px LPC frame with the generated face: layers up to the head, the face, then the rest (hair, hats ...)."""
    if row not in lpc.ROW_Y:
        row = "walk"
    di = 0 if row in lpc.ONE_ROW else lpc.DIRS.index(direction)
    under = [[(0, 0, 0, 0)] * 64 for _ in range(64)]
    out = [[(0, 0, 0, 0)] * 64 for _ in range(64)]
    lays = [(z, rel, prs) for z, rel, prs, n in lpc.layers(body, row) if n == 64]
    for z, rel, prs in lays:
        if z < FACE_Z:
            got = lpc._crop(rel, col * 64, di * 64)
            if got:
                lpc.over(under, lpc.recolour(got, prs))
    px, glow = features(spec, body, under, row, direction, col)
    for y, line in enumerate(under):
        out[y] = list(line)
    for (x, y), c in px.items():
        out[y][x] = c
    for z, rel, prs in lays:
        if z >= FACE_Z:
            got = lpc._crop(rel, col * 64, di * 64)
            if got:
                lpc.over(out, lpc.recolour(got, prs))
    g = [[(0, 0, 0, 0)] * 64 for _ in range(64)]
    for (x, y), c in glow.items():
        if 0 <= x < 64 and 0 <= y < 64:
            g[y][x] = c
    lpc.over(out, g)
    for j in range(64):
        out[j] = [(0, 0, 0, 0) if (r, gg, b) == lpc.MAGENTA and a else (r, gg, b, a) for (r, gg, b, a) in out[j]]
    return out


# ---------------------------------------------------------------- preview + check

MAN = {"body_type": "male", "parts": [{"item": "body", "color": "light"}, {"item": "heads_human_male"},
                                      {"item": "hair_plain", "color": "dark brown"},
                                      {"item": "torso_clothes_longsleeve", "color": "blue"}, {"item": "legs_pants", "color": "brown"}]}
CRONE = {"body_type": "female", "parts": [{"item": "body", "color": "light"}, {"item": "heads_human_female_elderly"},
                                          {"item": "head_ears_elven"}, {"item": "head_nose_elderly"},
                                          {"item": "hair_long_messy", "color": "red"},
                                          {"item": "torso_clothes_robe", "variant": "dark gray"}]}


def preview(texts: list[str], path: Path, zoom: int = 6) -> None:
    """One row per face text, on both test bodies: down, left, right and two walk frames (bob + glow pulse)."""
    from PIL import Image, ImageDraw
    cells = (("walk", "down", 0), ("walk", "left", 0), ("walk", "right", 0), ("walk", "down", 2), ("slash", "down", 3))
    crop = (16, 8, 48, 40)                                       # the head, 32 x 32
    cw = (crop[2] - crop[0]) * zoom
    im = Image.new("RGBA", (2 * len(cells) * cw, len(texts) * (cw + 14)), (52, 52, 62, 255))
    dr = ImageDraw.Draw(im)
    for ti, text in enumerate(texts):
        spec = parse(text)
        for bi, body in enumerate((MAN, CRONE)):
            for ci, (r, d, c) in enumerate(cells):
                f = Image.new("RGBA", (64, 64))
                f.putdata([p for line in frame(body, spec, r, d, c) for p in line])
                f = f.crop(crop).resize((cw, cw), Image.NEAREST)
                im.alpha_composite(f, ((bi * len(cells) + ci) * cw, ti * (cw + 14)))
        dr.text((4, ti * (cw + 14) + cw), f"{text}  ->  {', '.join(spec['report']) or '-'}", fill=(230, 230, 230, 255))
    im.save(path)


def check() -> None:
    a = anchors()
    assert {k.split("/")[0] for k in a} == set(HEADS)
    assert group_of(CRONE) == "heads_human_female_elderly/female" and group_of(MAN) == "heads_human_male/male"
    m = "heads_human_male/male"
    e = eyes(m, "walk", "down", 0)
    assert set(e) == {"left", "right"} and e["right"][0] < e["left"][0], e      # facing down: own right = screen left
    assert eyes(m, "walk", "up", 0) == {}
    assert set(eyes(m, "walk", "left", 0)) == {"left"} and set(eyes(m, "walk", "right", 0)) == {"right"}
    # our sides match LPC's own left eyepatch: its pixels sit on the box we call "left"
    patched = {"body_type": "male", "parts": MAN["parts"][:2] + [{"item": "facial_eyepatch_left", "variant": "black"}]}
    for d in ("down", "left"):
        plain, lp = lpc.frame(MAN | {"parts": MAN["parts"][:2]}, "walk", d, 0), lpc.frame(patched, "walk", d, 0)
        ch = [(x, y) for y in range(64) for x in range(64) if plain[y][x] != lp[y][x]]
        x0, y0, x1, y1 = eyes(m, "walk", d, 0)["left"]
        inside = sum(1 for x, y in ch if x0 - 1 <= x <= x1 + 1 and y0 - 1 <= y <= y1 + 1)
        assert inside >= 8, (d, inside)
    s = parse("a weird one-eyed old haggy elf with glowing green eyes")
    assert s["eyes"]["left"]["state"] == "shut" and s["eyes"]["right"]["color"] == "green" and s["eyes"]["right"]["glow"]
    assert s["wrinkles"] and "one-eyed" in s["report"]
    assert parse("eyepatch over his right eye")["eyes"]["right"]["state"] == "patch"
    assert parse("a scar across her left cheek")["scar"] == ["left"]
    assert parse("plain")["report"] == []
    for text in ("eyepatch", "one-eyed", "red eyes", "glowing blue eyes", "scarred old man", "blind"):
        sp = parse(text)
        for body in (MAN, CRONE):
            plain = frame(body, parse("plain"), "walk", "down", 0)
            got = frame(body, sp, "walk", "down", 0)
            diff = sum(1 for y in range(64) for x in range(64) if plain[y][x] != got[y][x])
            assert diff >= 3, (text, diff)
            assert frame(body, sp, "walk", "up", 0) == frame(body, parse("plain"), "walk", "up", 0) or "patch" in text
    p0 = frame(MAN, parse("plain"), "walk", "down", 0)
    assert p0 == lpc.frame(MAN, "walk", "down", 0), "an empty face must not change the LPC frame"
    print("face check ok")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["extract"]:
        r = extract()
        for g, rows in r.items():
            seen = sum(1 for lines in rows.values() for line in lines for b in line if b)
            print(g, "frames with eyes:", seen)
    elif args[:1] == ["check"]:
        check()
    else:
        out = HERE / "out"
        out.mkdir(exist_ok=True)
        texts = args or ["plain", "one-eyed", "eyepatch over the left eye", "glowing red eyes", "green eyes",
                         "scar across the right eye", "old and wrinkled", "blind", "one-eyed old hag with glowing green eyes"]
        preview(texts, out / "faces.png")
        print("written:", out / "faces.png")
