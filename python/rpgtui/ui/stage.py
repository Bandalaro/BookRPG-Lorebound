"""Theatre stage band over STORY (game-ui-v2 stage 4 + §4.x). Numbers are §4.y of the spec.

resolve() reads the save's index.db: the player's real place -> a roomkit backdrop, the hero and everyone
in STATE `present` -> an LPC figure (npckit for species LPC lacks). backdrop_for() is the fallback (STATE
`backdrop` -> keyword table -> a shipped LPC place when one fits -> world background). lpc-everywhere.md: Stage
renders the band as the scene view's camera framed so every figure shows whole, head to feet (test-issues round 1:
1 art px per half-block px on a 28-row band, every 2nd / 3rd px picked on 14 / 10 rows, never averaged), with a time-of-day shift, the hero + up to 2 NPCs (the world's LPC hero stands in while nothing is resolved),
name tags on the rail row, weather, velvet curtains and a gold rail.

Self-check: `python -m rpgtui.ui.stage` (includes the data/stage_parity.txt hashes the Rust app must match).
"""
from __future__ import annotations

import re
import sys
import threading

from rich.text import Text

from ..art import artbin, assetlib, looks, lpc, lpc_look, lpc_words, npckit, pixelup, roomkit, sixel
from ..items import charsheet
from ..core import engine_native
from ..memory import ftsindex, graph
from . import hud, sceneview
from ..art.pixel_scene import Background, fit as fit_px, grid_rich
from .scene_view import BACKGROUNDS, DT_MS, world_name

STAGE_DIR = BACKGROUNDS / "stage"
BACKDROPS = sorted(p.stem for p in STAGE_DIR.glob("*.json"))
MIN_H, TALL_H, FULL_H = 34, 36, 58  # auto band: 10 rows when H >= 34, 14 when H >= 36, 28 when H >= 58
TALL_ROWS, SHORT_ROWS, FULL_ROWS = 14, 10, 28   # whole figures (test-issues round 1): 1 art px per band px at
                                    # 28 rows, every 2nd px at 14, every 3rd at 10 (sceneview.zoom; picked, never averaged)
BAND_MARGIN = 1                     # band px below the feet (was 2: with FIG_H 55 the zooms stay 1 / 2 / 3; owner OK 2026-12-01)
CAST_MAX = 3                        # hero + 2 (the rest stay in the HUD list)
LPC_PLACE = {"castle_hall": "castle_hall", "throne_room": "castle_hall", "tavern": "tavern", "forest": "forest",
             "village": "village", "cave": "dungeon"}   # backdrop id -> shipped LPC place (assets/lpc/places)
LPC_INDOOR = frozenset(("castle_hall", "tavern", "dungeon"))
LIGHT_MAX, HALO = 64, 3             # night, per band px: a warm bright blob of 2..64 px is a light; it warms the px
                                    # within 3 of it (lights() scales both to the art: 384x192 = 16x the area, 4x the reach)
ART = 4                             # art px per band px: the HD art is 384x192 (figures 64x96) on the 96x48 band layout
NIGHT_HALO = (1.0, (255, 160, 80), .14)
NIGHT_IN = (.76, (255, 150, 70), .15)        # night indoors is lamp light, not moonlight
INDOOR = frozenset("apartment castle_hall cave hospital library nightclub office police_station tavern temple "
                   "throne_room".split())    # the hand-made backdrops that are rooms (a kit backdrop knows itself)
BOB = (48, 10, 13)                  # idle: figure i stands 1 px lower while (f + 13 i) % 48 < 10
EXT_FEET = 144                      # kit exterior: the art row the cast stands on (384x192 kit: shows rows 52..155)
# round(1000 sin(2 pi i / 64)): weather reads this table, never libm, so both apps give the same pixels
SIN64 = (0, 98, 195, 290, 383, 471, 556, 634, 707, 773, 831, 882, 924, 957, 981, 995,
         1000, 995, 981, 957, 924, 882, 831, 773, 707, 634, 556, 471, 383, 290, 195, 98,
         0, -98, -195, -290, -383, -471, -556, -634, -707, -773, -831, -882, -924, -957, -981, -995,
         -1000, -995, -981, -957, -924, -882, -831, -773, -707, -634, -556, -471, -383, -290, -195, -98)
INK = (11, 13, 28)                  # #0b0d1c tag bg
CURTAIN = ((90, 15, 26), (122, 20, 36), (142, 26, 44))   # #5a0f1a #7a1424 #8e1a2c
RAIL = (201, 162, 39)               # #c9a227
STRIP_BG, STRIP_FG = "#1a1426", "#c9bfda"

# first id whose words occur wins; checked on STATE backdrop, then position, then scene.
# each word matches whole, optionally + s/es ("inn" -> inns, never "inner").
KEYWORDS = [
    ("throne_room", "throne|throne room|audience chamber"),
    ("watchtower", "watchtower|tower|battlement|rampart|lookout|parapet"),
    ("sect_courtyard", "sect|courtyard|dojo|monastery|pavilion|training ground"),
    ("temple", "temple|shrine|church|cathedral|chapel|sanctum|altar|abbey"),
    ("castle_hall", "castle|keep|palace|fortress|citadel|great hall|hall|court|manor"),
    ("nightclub", "nightclub|night club|club|disco|rave|dance floor|casino"),
    ("tavern", "inn|tavern|bar|pub|saloon|alehouse|taproom|canteen|teahouse"),
    ("ship_deck", "ship|deck|aboard|boat|galleon|vessel|ferry"),
    ("docks", "dock|pier|harbor|harbour|port|wharf|quay|marina|jetty|warehouse"),
    ("police_station", "police|precinct|interrogation|jail|lockup|holding cell|sheriff|cell block"),
    ("train_station", "train|station|platform|railway|subway|metro"),
    ("hospital", "hospital|clinic|infirmary|ward|medical|morgue|surgery"),
    ("library", "library|archive|bookshop|bookstore|scriptorium|study"),
    ("office", "office|bureau|headquarters|agency|boardroom|registry|annex"),
    ("apartment", "apartment|flat|bedroom|home|house|loft|condo|dorm|safehouse"),
    ("rooftop", "roof|rooftop|skyline"),
    ("alley", "alley|alleyway|backstreet|slum|gutter|sewer"),
    ("village", "village|hamlet|town|farm|cottage|mill|settlement"),
    ("city_street", "street|road|avenue|boulevard|plaza|square|market|downtown|city|intersection"),
    ("forest", "forest|wood|woods|grove|jungle|glade|thicket|bamboo"),
    ("mountain_pass", "mountain|pass|cliff|peak|ridge|canyon|valley|gorge|summit"),
    ("desert", "desert|dune|sand|wasteland|badlands|oasis"),
    ("snowfield", "snowfield|tundra|glacier|ice field|arctic"),
    ("cave", "cave|cavern|grotto|mine|tunnel|dungeon|crypt|catacomb|lair"),
]
_KW = [(bid, re.compile(rf"\b(?:{keys})(?:s|es)?\b")) for bid, keys in KEYWORDS]

WEATHER = [   # first match wins, on scene + position + world_date
    ("storm", re.compile(r"\bstorm(?:s|y)?\b")),
    ("rain", re.compile(r"\b(?:rain(?:s|y|ing|fall)?|downpour)\b")),
    ("snow", re.compile(r"\bsnow(?:s|y|ing|fall)?\b")),
    ("embers", re.compile(r"\b(?:ash(?:es)?|embers?|fires?)\b")),
    ("fog", re.compile(r"\b(?:fog(?:gy)?|mist(?:s|y)?)\b")),
]
TOD_WORDS = [   # after an HH:MM hour, first match wins
    ("night", re.compile(r"\b(?:night|midnight|nighttime)\b")),
    ("dusk", re.compile(r"\b(?:dusk|sunset|twilight|evening|nightfall)\b")),
    ("dawn", re.compile(r"\b(?:dawn|sunrise|daybreak)\b")),
    ("day", re.compile(r"\b(?:day|morning|noon|midday|afternoon)\b")),
]
TOD_SHIFT = {   # (multiply, tint colour, tint amount): c' = lerp(c * mul, tint, amt)
    "dawn": (1.0, (255, 190, 170), .10),
    "dusk": (.92, (255, 130, 90), .14),
    "night": (.70, (20, 28, 70), .15),
}


def _words(text: str) -> str:
    return re.sub(r"[-_:@/]+", " ", hud.clean(text).lower())


def keyword_backdrop(text: str) -> str | None:
    t = _words(text)
    return next((bid for bid, rx in _KW if rx.search(t)), None) if t else None


def backdrop_for(h: dict) -> str | None:
    """STATE backdrop if it is a known id, else the keyword table on backdrop / position / scene."""
    b = hud.clean(h.get("backdrop")).lower()
    if b in BACKDROPS:
        return b
    for text in (b, h.get("position", ""), h.get("scene", "")):
        if (k := keyword_backdrop(text)):
            return k
    return None


def _lines(row: dict | None) -> tuple:
    """A looks row's RAW text as the list of strings the kits read (a phrase never spans two)."""
    text = (row or {}).get("text") or ""
    return tuple(text.split("\n")) if text else ()


def npc_id(seg: str, look, names: dict) -> str:
    """§4.z: a `present` entry's first segment -> an npc id: a looks row, an alias, else a seeded one."""
    if ":" in seg and look(seg):
        return seg
    if " " not in seg and look("npc:" + seg):
        return "npc:" + seg
    ws = seg.lower().split()
    for n in range(len(ws), 0, -1):
        nid = names.get(" ".join(ws[:n]), "")
        if nid.startswith("npc:"):
            return nid
    return lpc_look.npc_key(seg)


_RESOLVE = threading.Lock()      # one index sync at a time (the app resolves off the UI thread)


def resolve(game_dir, h: dict, world: str | None):
    """§4.z, once per HUD refresh, off the UI thread (the index sync takes seconds on a big save):
    (roomkit.Backdrop of the player's real place | None, [64x96 kit figure] for the hero + each
    `present` NPC, max 4). Every figure reads CAMPAIGN.md's `genre_lens` (the genre fence); the hero also
    wears STATE.md's `equipped` row. Any failure -> (None, [])."""
    try:
        with _RESOLVE:
            return _resolve(game_dir, h, world)
    except Exception:   # no DB / unreadable save / kit data missing: the §4.y fallbacks still draw a band
        return None, []


def _ctx(game_dir) -> dict:
    """What every figure of this save reads (index synced): world words, genre lens, art rating, scene row, equipped."""
    ftsindex.ensure_index(game_dir)
    camp = engine_native.state_map(game_dir, "CAMPAIGN.md")
    return {"look": lambda eid: lpc_look.hero_row(game_dir, ftsindex.look_for(game_dir, eid)) if eid == "@protagonist"
            else ftsindex.look_for(game_dir, eid), "wk": game_dir.name,   # + body-mutations.md look words
            "ww": _lines(ftsindex.look_for(game_dir, "world")), "lens": camp.get("genre_lens") or None,
            "rating": engine_native.rating_art(engine_native.clamp_rating(camp)), "eq": charsheet.equipped_row(game_dir),
            "looks": lpc_look.load(game_dir)}


def look_spec(game_dir, nid: str = "@protagonist", text=None, fac=None, ftext=(), ctx: dict | None = None) -> dict | None:
    """lpc-look.md: a character's LPC spec, layered player rows (LOOK.md) > equipped gear (the hero) > words >
    harmonised fill. None when LPC is not installed or cannot draw the species."""
    if not lpc.available():
        return None
    c = ctx or _ctx(game_dir)
    who = lpc_look.who_key(nid)
    if text is None:
        text = _lines(c["look"](nid))
    sp = lpc_words.spec(c["wk"], nid, text, fac, ftext, c["ww"], c["lens"], c["eq"] if who == "hero" else None, c["rating"])
    if not sp["lpc"]:
        return None
    rows = c["looks"].get(who)
    return lpc_look.dress(sp, lpc_look.gear_of(game_dir), rows, c["rating"]) if who == "hero" else lpc_look.apply(sp, rows)


def _resolve(game_dir, h: dict, world: str | None):
    c = _ctx(game_dir)
    look, wk, ww, row_ = c["look"], c["wk"], c["ww"], lpc_words.scene_row(h.get("scene"))

    def figure(nid, text, fac, ftext):
        """lpc-art.md: an LPC figure (1x native, walk frame 0 facing down, or the scene's combat / sit row) when
        assets/lpc is installed and LPC can draw this species; else the 64x96 npckit figure."""
        try:
            sp = look_spec(game_dir, nid, text, fac, ftext, c)
            if sp:
                return lpc_words.figure(sp, row_)    # lpc-everywhere.md: drawn 1x on half-blocks too
        except (OSError, KeyError, ValueError):
            pass
        return npckit.npc(wk, nid, text, fac, ftext, ww, c["lens"], c["eq"] if nid == "@protagonist" else None)
    room = None
    pid = ftsindex.place_for_position(game_dir, h["position_raw"])
    row = look(pid) if pid else None
    if row:
        fac = row["faction"]
        room = roomkit.backdrop(wk, pid, None if row["place_kind"] == "other" else row["place_kind"],
                                (row["label"] or "",) + _lines(row), ww, fac, _lines(look(fac)) if fac else ())
    figs = [figure("@protagonist", _lines(look("@protagonist")), None, ())]   # CHARACTER.md's look + gear + /look
    names = graph.load_aliases(game_dir)["names"]
    for seg in h["present_raw"][:CAST_MAX - 1]:
        nid = npc_id(seg, look, names)
        row = look(nid)
        fac = row["faction"] if row else None
        figs.append(figure(nid, _lines(row) if row else (seg,), fac, _lines(look(fac)) if fac else ()))
    return room, figs   # lpc-look.md: imported hero / npc pictures are LPC rows now, never pixels beside LPC figures


# ---------------------------------------------------------------- player-imported art (player-assets.md)
def asset_px(asset: dict) -> list[list]:
    """A stored asset -> rows of (r, g, b) | None."""
    pal = [_rgb(c) for c in asset["palette"]]
    return [[None if r[i:i + 2] == ".." else pal[int(r[i:i + 2], 16)] for i in range(0, len(r), 2)]
            for r in asset["rows"]]


_ART: dict = {}      # (path, mtime_ns) -> loaded asset; stable ids for the view caches


def place_picture(game_dir, h: dict) -> tuple[dict, dict] | None:
    """lpc-look.md: the imported background / scene picture of the current place (background first, then scene; the
    scene title is a scene key too) -> (ASSETS.md entry, asset) | None. Shown as a framed painting in the scene
    view (p), never as the band behind LPC figures."""
    keys = hud.place_keys(h)
    for kind, ks in (("background", keys), ("scene", keys + [k for k in [hud.short(h.get("scene"))] if k])):
        for k in ks:
            if (e := assetlib.find(game_dir, kind, k)):
                p = game_dir / "ASSETS" / f"{e['id']}.json"
                try:
                    key = (str(p), p.stat().st_mtime_ns)
                except OSError:
                    return None
                if key not in _ART:
                    _ART[key] = assetlib.load(game_dir, e["id"])
                return (e, _ART[key]) if _ART[key] else None
    return None


class _RoomBg:
    """A roomkit.Backdrop behind pixel_scene.Background's interface (px, tick)."""

    def __init__(self, room):
        self.room, self.i, self.t = room, 0, 0

    @property
    def px(self):
        return self.room.frame(self.i)

    def tick(self, dt_ms):
        self.t += dt_ms
        while self.t >= self.room.ms[self.i]:
            self.t -= self.room.ms[self.i]
            self.i = (self.i + 1) % roomkit.FRAMES


def weather(h: dict) -> str | None:
    t = _words(" ".join(h.get(k, "") for k in ("scene", "position", "world_date")))
    return next((w for w, rx in WEATHER if rx.search(t)), None)


def time_of_day(world_date: str) -> str | None:
    t = hud.clean(world_date).lower()
    m = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm|a\.m\.|p\.m\.)?", t)
    if m and int(m.group(1)) < 24:
        hr = int(m.group(1)) % 12 + (12 if (m.group(3) or "").startswith("p") else 0) if m.group(3) \
            else int(m.group(1))
        return "dawn" if 5 <= hr < 7 else "day" if 7 <= hr < 17 else "dusk" if 17 <= hr < 20 else "night"
    return next((n for n, rx in TOD_WORDS if rx.search(t)), None)


def _lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _rgb(h: str):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


class Stage:
    """One backdrop + the cast. tick() at 16 fps, render(width, rows, ...) -> rich Text of `rows` lines.
    The band is the scene view's camera framed head to feet (sceneview.compose_fit: z art px per band px, picked,
    never averaged; feet BAND_MARGIN px above the band's bottom edge)."""

    def __init__(self, world: str | None, bid: str | None, room=None):
        self.world, self.bid = world, bid
        self.key = room or bid               # backdrop identity: the app rebuilds the Stage when it changes
        if room:                           # §4.z: the real place; the cast stands on art row 36 outdoors
            self.bg, self.floor = _RoomBg(room), EXT_FEET if room.exterior else roomkit.FLOOR_Y
            self.indoor = not room.exterior
        else:
            name = LPC_PLACE.get(bid) if bid else lpc_words.heroes().get(world or "", {}).get("place")
            if name and name in lpc.places():          # lpc-everywhere.md: a shipped LPC place when one fits
                self.bg = lpc.Place(name)
                self.floor, self.indoor = self.bg.floor, name in LPC_INDOOR
            else:
                src = STAGE_DIR / f"{bid}.json" if bid else BACKGROUNDS / f"{world}.json"
                data, raw = artbin.load(src)
                self.bg = Background(data, raw)
                self.floor = data.get("floor_y", self.bg.anchor[1] + self.bg.h * 31 // 48)
                self.indoor = bid in INDOOR
        self._looks: dict = {}               # (id(frame), tod, flash) -> (frame, {(ax, ay): recoloured px})
        self._frames: dict = {}              # id(figure) -> (figure, sceneview frames)
        self._last: tuple = (None, None, None)   # (key, keep-alive, grid before weather) of the last band
        self.f = 0

    def tick(self) -> None:
        self.f += 1
        self.bg.tick(DT_MS)

    def cast_figs(self, figs=()) -> list:
        """The figures to draw: the resolved ones, else the world's own LPC hero standing in for the hero
        (lpc-everywhere.md; was the pixel_scenes chibi), else nobody."""
        figs = [fg for fg in figs if fg]
        if figs:
            return figs
        hero = lpc_words.world_hero(self.world) if self.world in hud.WORLDS else None
        return [hero] if hero else []

    def _lights(self, src):
        """Night (§4.z): per art px 2 = a light (stays lit), 1 = within HALO px of one (warmed), 0 = dark.
        Cached per backdrop frame."""
        return lit_map(src)

    def _look(self, src, tod: str | None, flash: bool):
        """The art px recolour for this time of day / storm flash (None = as drawn)."""
        mul, tint, amt = NIGHT_IN if tod == "night" and self.indoor else TOD_SHIFT.get(tod, (1.0, (0, 0, 0), 0.0))
        lit = self._lights(src) if tod == "night" else None
        if not (amt or lit or flash):
            return None

        # display-fixes.md (slow): an art px's recolour depends only on (frame, tod, flash, ax, ay): memoised, so a
        # new pose no longer re-lerps the whole backdrop. ponytail: one dict per (frame, look), at most 96*48*a*a px
        memo = self._looks.setdefault((id(src), tod, flash), (src, {}))[1]   # keeps src alive: its id stays its own

        def look(ax, ay, p):
            hit = memo.get((ax, ay))
            if hit is not None:
                return hit
            q = p
            lv = lit[ay][ax] if lit else 0            # night: lamps, fires and lit windows stay on
            if lv == 1:
                q = _lerp(tuple(c * NIGHT_HALO[0] for c in q), NIGHT_HALO[1], NIGHT_HALO[2])
            elif amt and not lv:
                q = _lerp(tuple(c * mul for c in q), tint, amt)
            q = memo[(ax, ay)] = _lerp(q, (200, 210, 255), .5) if flash else q
            return q
        return look

    def _poses(self, fig):
        hit = self._frames.get(id(fig))
        if hit is None:
            hit = self._frames[id(fig)] = (fig, sceneview.frames_of(fig))   # keeps fig alive: its id stays its own
        return hit[1]

    def grid(self, bw: int, rows: int, cast: list[str], tod: str | None, wx: str | None, k: int = 1, figs=()):
        """The band's pixels, k logical px per band px (k=1 = the half-block grid; k > 1 = nearest copies for HD).
        Backdrop + figures through sceneview.compose_fit (whole figures, PITCH art px apart, centred), then weather, curtains and rail. cast[0] = hero, cast[1:] = present; figs[i] = cast[i]'s figure.
        -> (grid of bw*k x rows*2*k px, [(cell x, text row, tag, style)])."""
        f, src, ph = self.f, self.bg.px, rows * 2
        flash = wx == "storm" and f % 70 < 2
        figs = self.cast_figs(figs)
        n = min(len(cast), len(figs), fit(bw, zoom(rows)))
        cast, frames = cast[:n], [self._poses(fg) for fg in figs[:n]]
        pose = tuple(id(sceneview.pose(fr, i, f)) for i, fr in enumerate(frames))
        key = (id(src), self.floor, tod, flash, bw, rows, tuple(cast), pose)
        if self._last[0] != key:
            g, _, _ = sceneview.compose_fit(src, self.floor, frames, bw, ph, f, BAND_MARGIN, self._look(src, tod, flash))
            self._last = (key, (src, figs, frames), g)
        grid = [row[:] for row in self._last[2]]
        self._weather(grid, bw, ph, wx, f)
        for y in range(ph):   # 3-px curtain columns at the band edges
            for x in range(3):
                grid[y][x] = _drape(bw, x, y)
                grid[y][bw - 1 - x] = _drape(bw, bw - 1 - x, y)
        grid[0] = [RAIL] * bw
        if k > 1:
            grid = rescale(grid, 1, k)
        return grid, [(a, 0, tag, f"bold {hud.name_colour(name)} on #0b0d1c")
                      for name, (a, tag) in zip(cast, tag_row(cast, slots(n, bw, zoom(rows)), bw))]

    def render(self, bw: int, rows: int, cast: list[str], tod: str | None, wx: str | None, accent: str,
               figs=()) -> Text:
        """The band as half-block cells + name tags."""
        grid, tags = self.grid(bw, rows, cast, tod, wx, 1, figs)
        lines = grid_rich(grid).split("\n")
        for a, tr, tag, style in tags:
            ln = lines[tr]
            lines[tr] = Text.assemble(ln[:a], (tag, style), ln[a + len(tag):])
        return Text("\n").join(lines)

    def hd(self, bw: int, rows: int, cast: list[str], tod: str | None, wx: str | None, cell: tuple[int, int],
           figs=()):
        """§5 HD band: the same 1x picture with holes where the name tags are; pixel detail (pixelup.DETAIL 2 / 4)
        runs Scale2x / Scale4x over it, capped so a logical px is never smaller than a device px (one band px =
        one cell wide, half a cell high). -> (grid, x edges, y edges)."""
        d = min(pixelup.DETAIL, max(1, min(cell[0], cell[1] // 2)))
        d = 4 if d >= 4 else 2 if d >= 2 else 1
        grid, tags = self.grid(bw, rows, cast, tod, wx, 1, figs)
        grid = pixelup.upscale(grid, d)
        for a, tr, tag, _ in tags:
            x1 = min(d * bw, d * (a + len(tag)))
            for y in range(2 * d * tr, 2 * d * (tr + 1)):
                grid[y][d * a:x1] = [None] * (x1 - d * a)
        return grid, sixel.edges(d * bw, cell[0], d), sixel.edges(2 * d * rows, cell[1], 2 * d)

    @staticmethod
    def _weather(grid, bw: int, ph: int, wx: str | None, f: int, k: int = 1) -> None:
        def block(x, y):   # the k x k logical px of art px (x, y); x wraps, y off the band = nothing
            x, y = int(x) % bw, int(y)
            return [(y * k + v, x * k + u) for v in range(k) for u in range(k)] if 0 <= y < ph else []

        def put(x, y, c, a):
            for gy, gx in block(x, y):
                grid[gy][gx] = _lerp(grid[gy][gx], c, a)

        def mark(x, y):   # rain / snow: lighten 45% on dark art, darken 35% on light art
            for gy, gx in block(x, y):
                p = grid[gy][gx]
                lum = (.2126 * p[0] + .7152 * p[1] + .0722 * p[2]) / 255
                grid[gy][gx] = _lerp(p, (255, 255, 255), .45) if lum < .5 else tuple(round(c * .65) for c in p)

        def seed(tag, i):
            return hud.fnv1a32(f"{tag}{i}".encode())

        def sin(i):       # 1000 sin(2 pi i / 64), from the table
            return SIN64[i % 64]
        if wx in ("rain", "storm"):
            for i in range(60):
                h = seed("r", i)
                y = (h % ph + f * 1.2) % (ph + 2) - 1
                x = h // ph % (bw + 8) - f * .3
                for j in range(3):
                    mark(x, y - j)
        elif wx == "snow":
            for i in range(40):
                h = seed("s", i)
                mark(h // ph % bw - (sin(f + 10 * i) < 0), (h % ph + f // 4) % ph)
        elif wx == "embers":
            for i in range(30):
                h = seed("e", i)
                put(h // ph % bw - (sin(3 * f // 2 + 10 * i) < 0), ph - 1 - (h % ph + 2 * f // 5) % ph,
                    (242, 165, 65) if i % 2 else (255, 210, 122), .85)
        elif wx == "fog":
            for j, y0 in enumerate((ph - 11, ph - 6)):
                for y in range(y0, y0 + 3):
                    for x in range(bw):   # band 0 drifts right 1/2 px a frame, band 1 left 7/20
                        a = sin(3 * (2 * x + f) // 4 if j == 0 else 3 * (20 * x - 7 * f) // 40 + 20)
                        put(x, y, (205, 210, 220), (168 + 112 * a // 1000) / 1000)


def _drape(bw: int, x: int, y: int):
    """Velvet folds at band px (x, y): the curtain columns, and the proscenium beyond the art."""
    c = min(x, bw - 1 - x) % 3
    return CURTAIN[0] if c == 0 or (c == 2 and y % 3 == 0) else CURTAIN[c]


def rescale(grid, src: int, k: int):
    """A grid at src logical px per band px -> k per band px: the integer mean of each block (src > k) or
    nearest copies (src < k). rust stage::rescale is the twin (same integer maths)."""
    if src == k:
        return grid
    if src < k:
        m = k // src
        return [[p for p in row for _ in range(m)] for row in grid for _ in range(m)]
    m = src // k
    n = m * m
    return [[tuple(sum(grid[y * m + v][x * m + u][c] for v in range(m) for u in range(m)) // n for c in range(3))
             for x in range(len(grid[0]) // m)] for y in range(len(grid) // m)]


def zoom(rows: int) -> int:
    """Art px per band px for a band of `rows` text rows: whole figures, head to feet (sceneview.zoom)."""
    return sceneview.zoom(2 * rows, BAND_MARGIN)


def fit(bw: int, z: int = 1) -> int:
    """How many figures a band bw px wide (z art px per band px) shows side by side inside the curtains, max 3."""
    return max(1, min(CAST_MAX, sceneview.fits(z * (bw - 6))))


def slots(n: int, bw: int, z: int = 1) -> list[int]:
    """Band-x centres of n figures: the scene view's row, centred, PITCH art px apart, hero first (left)."""
    return [x // z for x in sceneview.slots(n, bw * z)]


def tag_row(names: list[str], xs: list[int], bw: int) -> list[tuple[int, str]]:
    """Name tags of one row -> [(cell x, text)]: ` NAME `, centred on its figure, then pushed apart so that two
    never touch (1 cell between) and all stay inside the curtains. Only when the row is too short for all of
    them the longest tag loses a letter at a time (the later one on a tie) and ends in "… "."""
    tags = [f" {n.upper()} " for n in names]
    ln = [len(t) for t in tags]
    room = bw - 6 - (len(tags) - 1)
    while sum(ln) > room and max(ln) > 3:
        ln[max(range(len(ln)), key=lambda i: (ln[i], i))] -= 1
    tags = [t if len(t) == m else t[:m - 2] + "… " for t, m in zip(tags, ln)]
    at, lim = [0] * len(tags), bw - 3
    for i in range(len(tags) - 1, -1, -1):       # right to left: nobody past the curtain or into its neighbour
        at[i] = lim = min(xs[i] - ln[i] // 2, lim - ln[i])
        lim -= 1
    lo = 3
    for i in range(len(tags)):                   # left to right: the same from the other side
        at[i] = max(at[i], lo)
        lo = at[i] + ln[i] + 1
    return list(zip(at, tags))


def figure_slots(bw: int, rows: int, cast: list[str], kit: int = CAST_MAX) -> list[tuple[str, int, int, int, int]]:
    """Pure layout, for hit-testing: the figures a band of bw cells x rows text rows shows for `cast` (hero
    first) -> [(name, x0, x1, y0, y1)], cells relative to the band's top-left, x1 / y1 exclusive. kit = how many
    figures there are (Stage.cast_figs). An LPC body is 32 art px wide (32 / z cells); it fills the band below the
    rail row. data/stage_parity.txt `layout` lines: the Rust app gives the same."""
    z = zoom(rows)
    n = min(len(cast), fit(bw, z), kit)
    return [(name, c - 16 // z, c + 16 // z, 1, rows) for name, c in zip(cast, slots(n, bw, z))]


def place_slot(bw: int, rows: int) -> tuple[int, int, int, int]:
    """The place (backdrop) area of the band, same units as figure_slots: everything inside the curtains.
    Figures stand in front of it: test them first."""
    return 3, bw - 3, 0, rows


_LIT: dict = {}     # id(backdrop frame) -> (frame, lights(frame)); shared so warm() can fill it off the UI thread


def lit_map(src) -> list[list[int]]:
    """lights(src), cached per backdrop frame (the entry keeps src alive: its id stays its own)."""
    hit = _LIT.get(id(src))
    if hit is None:
        if len(_LIT) > 64:   # ponytail: whole-cache reset, an LRU if backdrops ever churn faster than that
            _LIT.clear()
        hit = _LIT[id(src)] = (src, lights(src))
    return hit[1]


def warm(room, tod: str | None) -> None:
    """display-fixes.md (slow): a kit backdrop's loop frames (~2 s each in pure Python) and their night light maps,
    built off the UI thread when the scene resolves, so the band no longer freezes the screen on its first loop."""
    if room is not None:
        for t in range(roomkit.FRAMES):
            fr = room.frame(t)
            if tod == "night":
                lit_map(fr)


def lights(src) -> list[list[int]]:
    """Night map of a 96x48 backdrop frame: 2 = a light, 1 = within HALO px of one, 0 = neither. A light is
    an 8-connected blob of 2..LIGHT_MAX warm bright px (r >= 215, g >= 110, r - b >= 90): a flame, a lamp,
    a lit window - never a sunset sky or a dune (too big) nor one dithered px."""
    h, w = len(src), len(src[0])
    a = max(1, w // 96)                           # art px per band px
    lmax, halo = LIGHT_MAX * a * a, HALO * a
    warm = [[p[0] >= 215 and p[1] >= 110 and p[0] - p[2] >= 90 for p in row] for row in src]
    out = [[0] * w for _ in range(h)]
    seen = [[False] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            if warm[y][x] and not seen[y][x]:
                seen[y][x], blob, i = True, [(x, y)], 0
                while i < len(blob):
                    bx, by = blob[i]
                    i += 1
                    for v in (-1, 0, 1):
                        for u in (-1, 0, 1):
                            qx, qy = bx + u, by + v
                            if 0 <= qx < w and 0 <= qy < h and warm[qy][qx] and not seen[qy][qx]:
                                seen[qy][qx] = True
                                blob.append((qx, qy))
                if 2 <= len(blob) <= lmax:
                    for bx, by in blob:
                        out[by][bx] = 2
    near = []                                     # a light within `halo` px along x (running count) ...
    for row in out:
        pre = [0]
        for v in row:
            pre.append(pre[-1] + (v == 2))
        near.append([pre[min(w, x + halo + 1)] > pre[max(0, x - halo)] for x in range(w)])
    for x in range(w):                            # ... then along y: the (2 halo + 1)^2 square around each px
        pre = [0]
        for y in range(h):
            pre.append(pre[-1] + near[y][x])
        for y in range(h):
            if not out[y][x] and pre[min(h, y + halo + 1)] > pre[max(0, y - halo)]:
                out[y][x] = 1
    return out


def rows_for(h: int, force: bool | None) -> int:
    """Band rows for terminal height h: auto 28 (h >= 58) / 14 (h >= 36) / 10 (h >= 34) / 0; F2 on below 34 -> 10;
    F2 off -> 0."""
    auto = FULL_ROWS if h >= FULL_H else TALL_ROWS if h >= TALL_H else SHORT_ROWS if h >= MIN_H else 0
    return 0 if force is False else (auto or SHORT_ROWS) if force else auto


def strip_text(world: str | None, h: dict | None, wx: str | None, width: int, accent: str) -> Text:
    """` ◆ <WORLD NAME> · <position short> · <world_date short>[ · <weather>]` on #1a1426."""
    t = Text(no_wrap=True, style=f"{STRIP_FG} on {STRIP_BG}")
    t.append(" ◆ ", style=f"bold {accent}")
    t.append(world_name(world).upper() if world else "BOOKRPG", style="bold")
    rest = [hud.short(h["position"]), hud.short(h["world_date"])] if h else []
    if wx:
        rest.append(wx)
    for r in filter(None, rest):
        t.append(" · " + r)
    if t.cell_len > width:
        t = t[:max(0, width - 1)]
        t.append("…")
    t.append(" " * (width - t.cell_len))
    return t


def parity() -> tuple[dict, dict]:
    """data/stage_parity.txt -> ({case: sha256 of the band this build paints}, {case: the sha256 the file expects}).
    rust/src/ui/stage.rs (test stage_parity) builds the same bands from the same file."""
    import hashlib
    from pathlib import Path
    src = (Path(__file__).parent.parent / "data" / "stage_parity.txt").read_text(encoding="utf-8")
    kv = [(k.strip(), [x.strip() for x in v.split(" | ")]) for k, sep, v in
          (ln.strip().partition(" = ") for ln in src.splitlines() if ln.strip() and not ln.strip().startswith("#")) if sep]

    def one(k):
        return next((v[0] for a, v in kv if a == k), "")

    def every(k):
        return tuple(" | ".join(v) for a, v in kv if a == k)

    def opt(x):
        return None if x == "-" else x
    wk, world, ww = one("world_key"), one("hero_world"), every("world_words")
    lens = opt(one("genre_lens") or "-")
    eq = {k.strip().lower(): v.strip() for k, _, v in (p.partition("=") for p in one("hero_equip").split(";"))
          if k.strip()} if one("hero_equip") else None
    cast, figs = [one("hero")], [npckit.npc(wk, "@protagonist", every("hero_words"), None, (), ww, lens, eq)]
    for name, nid, fid in (v for a, v in kv if a == "npc"):
        cast.append(name)
        figs.append(npckit.npc(wk, nid, every(f"npc_words.{nid}"), opt(fid), every(f"faction_words.{fid}"), ww, lens))
    got = {}
    for name, pid, w, rows, k, ticks, tod, wx in (v for a, v in kv if a == "case"):
        _, kind, fid = next(v for a, v in kv if a == "place" and v[0] == pid)
        st = Stage(world, None, roomkit.backdrop(wk, pid, opt(kind), every(f"place_words.{pid}"), ww, opt(fid),
                                                 every(f"faction_words.{fid}")))
        for _ in range(int(ticks)):
            st.tick()
        g, _ = st.grid(int(w), int(rows), cast, opt(tod), opt(wx), int(k), figs)
        got[name] = hashlib.sha256(bytes(v for row in g for px in row for v in px)).hexdigest()
    want = {name: one(f"sha256.{name}") for name in got}
    for bw, rows, kit, *exp in (v for a, v in kv if a == "layout"):    # the figure slots, tags and place of the same cast
        got[f"layout {bw}x{rows} kit={kit}"] = layout_line(int(bw), int(rows), cast, int(kit))
        want[f"layout {bw}x{rows} kit={kit}"] = " | ".join(exp)
    return got, want


def layout_line(bw: int, rows: int, cast: list[str], kit: int) -> str:
    """`layout` lines of stage_parity.txt: "name:x0-x1:y0-y1 ..; tag@x:text ..; place:x0-x1:y0-y1"."""
    fs = figure_slots(bw, rows, cast, kit)
    tags = tag_row([f[0] for f in fs], slots(len(fs), bw, zoom(rows)), bw)
    return "; ".join((" ".join(f"{n}:{x0}-{x1}:{y0}-{y1}" for n, x0, x1, y0, y1 in fs),
                      " ".join(f"tag@{a}:{t.strip()}" for a, t in tags), "place:%d-%d:%d-%d" % place_slot(bw, rows)))


def write_parity(got: dict) -> None:
    """`python -m rpgtui.ui.stage --write`: rewrite the sha256 / layout lines of data/stage_parity.txt (art changed)."""
    from pathlib import Path
    f = Path(__file__).parent.parent / "data" / "stage_parity.txt"
    out = []
    for ln in f.read_text(encoding="utf-8").splitlines():
        k = ln.partition(" = ")[0].strip()
        if k.startswith("sha256.") and k[7:] in got:
            ln = f"{k} = {got[k[7:]]}"
        elif k == "layout":
            bw, rows, kit = [x.strip() for x in ln.partition(" = ")[2].split(" | ")][:3]
            ln = f"layout = {bw} | {rows} | {kit} | {got[f'layout {bw}x{rows} kit={kit}']}"
        out.append(ln)
    f.write_text("\n".join(out) + "\n", encoding="utf-8")


def demo() -> None:
    assert len(BACKDROPS) == 24
    assert {bid for bid, _ in KEYWORDS} == set(BACKDROPS)
    h = {"backdrop": "tavern", "position": "the old watchtower", "scene": "", "world_date": ""}
    assert backdrop_for(h) == "tavern"
    assert backdrop_for({**h, "backdrop": ""}) == "watchtower"
    assert backdrop_for({**h, "backdrop": "Pier 9 at night"}) == "docks"
    assert backdrop_for({"position": "Tower 007", "scene": ""}) == "watchtower"
    assert backdrop_for({"position": "Asterian royal court, formal hearing chamber", "scene": ""}) == "castle_hall"
    assert backdrop_for({"position": "the inner sanctum", "scene": ""}) == "temple"      # "inner" is not "inn"
    assert backdrop_for({"position": "Central police station", "scene": ""}) == "police_station"
    assert backdrop_for({"position": "a quiet spot", "scene": "nothing here"}) is None
    assert backdrop_for({"position": "the village square", "scene": ""}) == "village"
    assert weather({"scene": "a storm breaks", "position": "", "world_date": ""}) == "storm"
    assert weather({"scene": "Rainwell office", "position": "train station", "world_date": ""}) is None
    assert weather({"scene": "heavy rainfall", "position": "", "world_date": ""}) == "rain"
    assert weather({"scene": "fog rolls in", "position": "", "world_date": "night"}) == "fog"
    assert time_of_day("11 March 2149, 19:25") == "dusk" and time_of_day("11:42 pm") == "night"
    assert time_of_day("06:10") == "dawn" and time_of_day("12:00 pm") == "day" and time_of_day("12:30 am") == "night"
    assert time_of_day("late evening") == "dusk" and time_of_day("After two days of travel") is None
    assert (rows_for(60, None), rows_for(40, None), rows_for(35, None), rows_for(30, None)) == (28, 14, 10, 0)
    assert (rows_for(30, True), rows_for(40, False), rows_for(40, True)) == (10, 0, 14)
    assert (zoom(28), zoom(14), zoom(10)) == (1, 2, 3)          # whole figures: 56 px of view for 28 / 14 / 10 rows
    assert slots(3, 140) == [30, 70, 110] and slots(1, 92) == [46] and slots(0, 92) == []
    assert slots(2, 92) == [26, 66]                                           # centred, sceneview.PITCH apart
    assert (fit(92), fit(72), fit(60), fit(140), fit(30)) == (2, 1, 1, 3, 1)
    assert tag_row(["Hale", "Nella Saye", "A tired medic"], [13, 64, 79], 92) == [(10, " HALE "), (58, " NELLA SAYE "), (72, " A TIRED MEDIC ")]
    long = tag_row(["Prince Caelan Aurevane", "Lady Seraphine Valcourt", "Grandmaster Ironwood"], [13, 64, 79], 92)
    assert long == [(3, " PRINCE CAELAN AUREVANE "), (41, " LADY SERAPHINE VALCOURT "), (67, " GRANDMASTER IRONWOOD ")]
    tight = tag_row(["Prince Caelan Aurevane", "Lady Seraphine Valcourt", "Grandmaster Ironwood"], [13, 44, 59], 72)
    assert [t for _, t in tight] == [" PRINCE CAELAN AUREV… ", " LADY SERAPHINE VAL… ", " GRANDMASTER IRONWO… "]
    assert all(a + len(t) < b for (a, t), (b, _) in zip(tight, tight[1:])) and tight[0][0] == 3 and tight[-1][0] + len(tight[-1][1]) == 69
    assert figure_slots(140, 28, ["Hale", "Ann", "Bo", "Cy"]) == [("Hale", 14, 46, 1, 28), ("Ann", 54, 86, 1, 28), ("Bo", 94, 126, 1, 28)]
    assert figure_slots(140, 14, ["Hale", "Ann", "Bo"]) == [("Hale", 42, 58, 1, 14), ("Ann", 62, 78, 1, 14), ("Bo", 82, 98, 1, 14)]
    assert figure_slots(92, 28, ["Hale", "Ann"], 1) == [("Hale", 30, 62, 1, 28)] and place_slot(92, 13) == (3, 89, 0, 13)
    lamp = [[(40, 40, 60)] * 96 for _ in range(48)]
    lamp[10][10] = lamp[10][11] = (255, 207, 90)                             # a 2-px lamp; one stray px; a 10x10 dune
    lamp[30][50] = (255, 140, 50)
    for y in range(20, 30):
        lamp[y][70:80] = [(240, 200, 120)] * 10
    m = lights(lamp)
    assert (m[10][10], m[10][13], m[8][9], m[10][15], m[30][50], m[25][75], m[25][68]) == (2, 1, 1, 0, 0, 0, 0)
    import math
    assert SIN64 == tuple(round(1000 * math.sin(2 * math.pi * i / 64)) for i in range(64))
    # the band = the scene view's camera, whole figures; never averaged
    st = Stage("detective", "docks")                     # nothing resolved: the world's LPC hero stands in
    if lpc.available():
        hero = lpc_words.world_hero("detective")
        assert st.cast_figs() == [hero] and st.cast_figs([None, hero]) == [hero]
    for bw, rows in ((92, 14), (80, 10), (140, 28)):
        lines = st.render(bw, rows, ["Hale", "Doyle", "Nella Saye"], "night", "storm", "#6fb7ff").split("\n")
        assert len(lines) == rows and all(ln.cell_len == bw for ln in lines)
        g1, tags = st.grid(bw, rows, ["Hale", "Doyle", "Nella Saye"], "night", "storm")
        assert (len(g1[0]), len(g1)) == (bw, 2 * rows) and [t[1] for t in tags] == [0] * len(tags)
        assert ("HALE" in lines[0].plain) == lpc.available()
        g2, xb, yb = st.hd(bw, rows, ["Hale", "Doyle", "Nella Saye"], "night", "storm", (10, 20))
        hole = {x for a, r, tag, _ in tags for x in range(a, a + len(tag))}
        assert all((g2[0][x] is None) == (x in hole) for x in range(bw))     # pixel detail 1: the 1x picture
        assert g2[2 * rows - 1] == g1[2 * rows - 1] and (xb[-1], yb[-1]) == (bw * 10, rows * 20)
    assert strip_text("detective", None, None, 30, "#ffffff").cell_len == 30
    # §4.z: a kit backdrop + the cast: exterior floor art row 144 under the feet, whole figures
    quay = roomkit.backdrop("w", "loc:quay", "dock", ["Tower Quay", "docks at night"], "trams")
    figs = [npckit.npc("w", "@protagonist", "a grey coat"), npckit.npc("w", "npc:a", "a red scarf"), npckit.npc("w", "npc:b", ())]
    st = Stage("detective", None, quay)
    assert (st.floor, Stage(None, None, roomkit.backdrop("w", "loc:inn", "tavern")).floor) == (144, 180)
    st.f = 20
    fr = [sceneview.frames_of(fg) for fg in figs]
    g, tags = st.grid(140, 28, ["Hale", "Ann", "Bo"], None, None, 1, figs)
    want, xs, z = sceneview.compose_fit(quay.frame(0), 144, fr, 140, 56, 20, BAND_MARGIN)
    assert z == 1 and g[5][40] == want[5][40] and xs == slots(3, 140) and [t[1] for t in tags] == [0, 0, 0]
    assert g[5][3:-3] == want[5][3:-3], "the band is the 1x scene: nothing averaged"
    assert st.grid(140, 28, ["Hale", "Ann", "Bo"], None, None, 2, figs)[0][10][80] == g[5][40]   # k=2: nearest
    g14 = st.grid(140, 14, ["Hale", "Ann", "Bo"], None, None, 1, figs)[0]
    big, _ = sceneview.compose(quay.frame(0), 144, fr, 280, 56, 20, 56 - BAND_MARGIN)
    assert [r[3:-3] for r in g14[1:]] == [r[::2][3:-3] for r in big[2::2]], "14 rows = every 2nd px of the 2x view"
    assert len(st.grid(92, 28, list("ABCDEF"), None, None, 1, figs)[1]) == 2
    assert len(st.grid(60, 28, list("ABCDEF"), None, None, 1, figs)[1]) == 1
    lone = Stage(None, None, quay)                       # no world and nothing resolved: an empty stage
    assert len(lone.grid(96, 13, ["Hero", "Ann"], None, None, 1, figs[:2])[1]) == 2
    assert lone.grid(96, 13, ["Hero", "Ann"], None, None)[1] == []
    if lpc.places():                                     # an LPC place replaces the hand-made castle hall
        assert isinstance(Stage("action_fantasy", "castle_hall").bg, lpc.Place)
        assert isinstance(Stage("action_fantasy", None).bg, lpc.Place) and not isinstance(Stage("crime", "alley").bg, lpc.Place)
    got, want = parity()                                 # the bands the Rust app must paint, pixel for pixel
    if "--write" in sys.argv:
        write_parity(got)
        got, want = parity()
    assert len(got) >= 11 and got == want, "stage_parity.txt differs; this build gives:\n" + "\n".join(
        f"layout = {k[7:].replace('x', ' | ').replace(' kit=', ' | ')} | {v}" if k.startswith("layout ") else f"sha256.{k} = {v}" for k, v in got.items())
    names = {"jian lian": "npc:jian-lian", "rian": "@protagonist"}
    look = {"npc:nella-saye": 1, "tower:007": 1}.get
    assert npc_id("npc:nella-saye", look, names) == npc_id("nella-saye", look, names) == "npc:nella-saye"
    assert npc_id("Jian Lian with sword", look, names) == "npc:jian-lian"
    assert npc_id("Royal clerks", look, names) == "npc:royal-clerks" and npc_id("Rian", look, names) == "npc:rian"
    from ..art import assetui   # no index card and no alias: the id LOOK.md rows are saved under, never npc:npc-<id>
    assert npc_id("npc:ann-vey", lambda e: None, {}) == "npc:ann-vey" == assetui.who_for("npc", "npc:ann-vey") \
        == assetui.who_for("npc", "Ann Vey")
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:          # an empty save: no place, a seeded hero + NPC
        g = Path(tmp) / "empty-save"
        g.mkdir()
        room, figs = resolve(g, {"position_raw": "the old mill", "present_raw": ["Ann"]}, None)
        def want(nid, text, fac=None, ftext=(), ww=(), eq=None, gear=()):   # lpc-art.md: LPC when installed, else the kit
            if lpc.available():                     # lpc-look.md: + the hero's equipped gear (item_look finishes)
                return lpc_words.figure(lpc_look.dress(lpc_words.spec("empty-save", nid, text, fac, ftext, ww, None, eq,
                                                                      "teen"), list(gear)))
            return npckit.npc("empty-save", nid, text, fac, ftext, ww, None, eq)
        assert room is None and len(figs) == 2 and figs[1] is want("npc:ann", ("Ann",))
        looks.seed_demo(g)                              # a real save: the place, its owner, a carded NPC
        h = {"position_raw": "location=loc:tankard, by the fire", "present_raw": ["npc:duke-aldric", "Mira Holt"]}
        room, figs = resolve(g, h, "detective")
        assert room.plan["kind"] == "tavern" and room.plan["faction_seed"]
        ww = ("A foggy port city", "canal noir")
        assert figs[0] is want("@protagonist", ("black braid, scarred cheek, oilskin coat",), None, (), ww,
                               charsheet.equipped_row(g), lpc_look.gear_of(g))   # the hero: CHARACTER.md's look + gear
        assert figs[1] is want("npc:duke-aldric", ("iron-grey beard, heavy fur mantle, signet ring",
                                                   "identity: Duke Aldric Varn, 54, lord of Greyhold,"),
                               "house:varn", ("grey long coats, silver crane emblem",), ww)
        if lpc.available():                             # the HD band at pixel detail 2: Scale2x of the 1x band
            keep, pixelup.DETAIL = pixelup.DETAIL, 2
            try:
                st2 = Stage("detective", None, room)
                gh, xb, yb = st2.hd(96, 13, ["Hero", "Duke"], None, None, (10, 20), figs)
                g1 = st2.grid(96, 13, ["Hero", "Duke"], None, None, 1, figs)[0]
                assert (len(gh[0]), len(gh), xb[-1], yb[-1]) == (96 * 2, 13 * 4, 960, 260)
                assert gh[4:] == pixelup.nearest(g1, 2)[4:]          # crisp: whole-pixel copies, no EPX
                pixelup.DETAIL = 4                      # 10x20 cells show 4x (a band px is 10x10 device px)
                assert len(st2.hd(96, 13, ["Hero", "Duke"], None, None, (10, 20), figs)[0][0]) == 96 * 4
            finally:
                pixelup.DETAIL = keep
        assert resolve(g, h, "detective")[0] is room, "cached"
    print(f"stage ok — {len(BACKDROPS)} backdrops, keywords, weather, time of day, render, kit place + cast, "
          f"{len(got)}/{len(got)} parity lines (7 bands + layouts)")


if __name__ == "__main__":
    demo()
