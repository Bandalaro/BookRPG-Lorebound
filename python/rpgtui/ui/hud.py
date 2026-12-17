"""Play-screen HUD data + rendering (game-ui-v2 stage 1). Mirror of rust/src/ui/hud.rs.

parse_tracks / parse_kv_numbers / world_for are the shared spec (§1.6, §1.7); read() gathers what
the sidebar shows from STATE.md / CAMPAIGN.md / CHARACTER.md; the *_text helpers render rich Text
for a given width plus the active juice (flash / pulse / ghost bar).

Self-check: `python -m rpgtui.ui.hud`.
"""
from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass
from pathlib import Path

from rich.text import Text

from ..core import engine_native
from . import theme
from ..core.store import P

MIN_W, MIN_H = 60, 20          # too-small guard
SIDEBAR_MIN_W, SIDEBAR_W = 100, 36
BAND_HYST, BAND_SETTLE = 3, 0.2   # New Game / Load Game: cols of buffer around SIDEBAR_MIN_W, s the size must hold


def band_layout(w: int, prev: bool | None) -> bool:
    """Top-band layout (True) or side panel? Hysteresis (test-issues round 1: the forge hero flickered): once in
    one layout, the width must pass SIDEBAR_MIN_W by BAND_HYST cols to switch. Twin: rust hud::band_layout."""
    if prev is None:
        return w < SIDEBAR_MIN_W
    return w < SIDEBAR_MIN_W + BAND_HYST if prev else w < SIDEBAR_MIN_W - BAND_HYST
ACCENT2 = "#4fc3c9"
FLASH_BAD, FLASH_GOOD, GHOST = "#5c1f1f", "#1f4d36", "#f7f0e0"
CRIT_FX = "sunburst"   # data/fx_tags.json name
CHIPS = ["/status", "/recall", "inventory", "skills", "/export", "/ghost", "/lineage", "/audit"]   # bare name = open that view (Chip)
# phase6-ui-audit.md: /help shows the app's own commands first, then the GM's answer. Twin: rust main.rs HELP
HELP = [
    "App commands (code, no story turn unless noted):",
    "  Journal  /quests /board /party /calendar /codex /home /roads /ripples /standing /learning  (←→ tabs)",
    "  Views    i inventory · k skills · j journal · m scene · w or /why [turn] · /fame · /ghost · /lineage",
    "           /arena · /race · /table · /boardgame",
    "  Time     /wait <duration> · /timeskip <duration> · /sleep · /rest · /eat <dish> · /use <item>",
    "           /train <skill> <duration> · /travel <place> · /enter <room>",
    "  Trade    /haggle <ware> · /buy <ware> [qty] · /identify · /repair · /upgrade <item>",
    "  Look     /look your LPC look (part + colour per slot) · /buy alone: try on the wares here · t in the bag: try on",
    "           m then p: the place's imported picture, framed",
    "  Home     /rent · /buyhome · /hire · /mount · /pet · /home upgrade <what>  (the AI invents it)",
    "           /stash put|take <item> [qty] · /stable <animal>",
    "  Games    /play <game> <bet> · /chess|/checkers <npc> [stake] · /move · /resign · /bet",
    "           /fish · /cook <recipe> : <items> · /contest <dish> · /arena seek|book|yield · /race enter|watch|run",
    "  Memory   /recall <query> · /search <query> · /graph <id> · /knows <npc> · /verify (dice ledger)",
    "  Run      /status · /export · /pack · /audit · /validate · /doctor · /calibrate · /retire",
    "  Keys     ctrl+s settings · ctrl+o import art · f1 or /credits · f2 stage · ctrl+c title",
    "           esc cancels the turn in progress (nothing saved; your move comes back)",
]

_NUM = r"-?\d+(?:\.\d+)?"
_TAG = re.compile(r"\s*\[T\d[^\]]*\]")


@dataclass
class Track:
    name: str
    value: float | None
    max: float | None
    raw: str


def _parts(value: str) -> list[tuple[str, str]]:
    """Cut at the first `;`, strip `{ }`, split on `,` -> [(name, rest)] for `name (=|:) rest` parts."""
    body = (value or "").split(";", 1)[0].strip().strip("{}").strip()
    out = []
    for part in body.split(","):
        m = re.match(r"\s*([^=:]+?)\s*[=:]\s*(.*?)\s*$", part)
        if m:
            out.append((m.group(1).strip().lower(), m.group(2)))
    return out


def _value(rest: str) -> tuple[float | None, float | None]:
    """`v`, `v/max` or `max=N` -> (value, max); anything else -> (None, None)."""
    m = re.fullmatch(rf"({_NUM})\s*(?:/\s*({_NUM}))?", rest)
    if m:
        return float(m.group(1)), (float(m.group(2)) if m.group(2) else None)
    m = re.fullmatch(rf"max\s*=\s*({_NUM})", rest)
    return (None, float(m.group(1))) if m else (None, None)


def _maxes(campaign_value: str) -> dict[str, float]:
    out = {}
    for name, rest in _parts(campaign_value):
        v, mx = _value(rest)
        if mx is not None or v is not None:
            out[name] = mx if mx is not None else v
    return out


def has_numeric_max(campaign_value: str) -> bool:
    return bool(_maxes(campaign_value))


def parse_tracks(state_value: str, campaign_value: str) -> list[Track]:
    maxes = _maxes(campaign_value)
    out = []
    for name, rest in _parts(state_value):
        v, mx = _value(rest)
        if v is not None:
            out.append(Track(name, v, mx if mx is not None else maxes.get(name), rest))
    if not out:
        return [Track("tracks", None, None, (state_value or "").strip())]
    return out


def parse_kv_numbers(value: str) -> list[tuple[str, float]]:
    out = []
    for name, rest in _parts(value):
        if re.fullmatch(_NUM, rest):
            out.append((name, float(rest)))
    return out


# --- world resolution (§1.6) ---------------------------------------------------
WORLD_KEYS = [
    ("action_fantasy", "fantasy|sword|kingdom|sorcery|arthur|camelot|fairy|myth|pantheon|norse|viking|olymp|asgard|dark lord|dark-lord|demon king|demon lord|grimdark|pirate|privateer|military|intrigue"),
    ("romance", "romance|love|villainess|palace|idol|cozy|cosy|academy|kitchen|culinary|shopkeep|crafter|healer|medical|magical girl|magical-girl"),
    ("wuxia", "wuxia|cultivation|xianxia|murim|sect|xuanhuan|spirit master"),
    ("regression", "regression|regress|reincarn|rebirth|reborn|second life|tower|system|hunter|litrpg|isekai|transmigrat|dungeon|tamer|npc|time travel|time-travel"),
    ("horror", "horror|haunt|gothic|yokai|death game|death-game|survival|post-apoc|post apoc|wasteland"),
    ("cyber_world", "cyber|neon|sci-fi|scifi|android|space|solar system|dystop|kaiju|superhero"),
    ("mafia", "mafia|famiglia"),
    ("detective", "detective|noir|inspector|espionage|spy|lawyer|courtroom|legal drama|legal-drama|steampunk|gaslight"),
    ("crime", "crime|heist|gang|western|outlaw"),
    ("mystery", "mystery|archive|puzzle|urban|afterlife|pulp|educational"),
]
WORLDS = sorted(p.stem for p in theme.SCENES.glob("*.json"))


def fnv1a32(data: bytes) -> int:
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


def dissolve_rank(x: int, y: int) -> int:
    """16-bit dissolve order of cell (x, y): fnv1a32("x,y") through the murmur3 fmix32 finaliser
    (plain FNV of short digit strings comes out in long runs -> streaks)."""
    h = fnv1a32(f"{x},{y}".encode())
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= h >> 16
    return h & 0xFFFF


NAME_COLOURS = ["#6fb7ff", "#e7c35a", "#7fe3b0", "#ff9a6b", "#c9a0ff", "#ff7a9c", "#4fc3c9", "#d9e36f"]


def name_colour(name: str) -> str:
    """Stable colour of a speaker / cast member: fnv1a32 of the first word, lower-cased, letters+digits only."""
    key = re.sub(r"[\W_]", "", (name.split() or [""])[0].lower())
    return NAME_COLOURS[fnv1a32(key.encode("utf-8")) % len(NAME_COLOURS)]


OLD_LOOKS = ("action_fantasy", "wuxia")          # pre-modern looks: never for a modern / future era
NEW_LOOKS = ("cyber_world",)                     # future look: never for a pre-modern era
_YEAR = re.compile(r"\b(1[0-9]{3}|2[0-9]{3})\b")


def world_era(fields: dict[str, str], year: int | None = None) -> str:
    """The save's era for its look: the world date's year wins (>= 2100 scifi, >= 1900 modern), else world.pick_era
    on genre_lens + genre + setting (the first era of a blend); "" when nothing names an era."""
    if year is not None and year >= 2100:
        return "scifi"
    if year is not None and year >= 1900:
        return "modern"
    from ..world import world as W   # lazy: world imports the prompt tree
    text = " ".join(fields.get(f) or "" for f in ("genre_lens", "genre", "setting"))
    era = W.pick_era(text).split("+")[0]
    low = " " + re.sub(r"[^a-z0-9]+", " ", text.lower()) + " "
    return era if any(" " + w + " " in low for w in W.D["eras"][era]["lens"]) else ""   # no era words: no gate


def world_from_fields(fields: dict[str, str], slug: str, year: int | None = None) -> str:
    """lpc-everywhere.md: an explicit `world` field naming a look wins (first keyword group). Else every look scores
    the distinct keywords it finds in genre_lens + genre + setting + title, looks the era rules out score nothing
    (a 2149 save is never the castle knight), the best score wins (ties: WORLD_KEYS order); no hit -> a look of
    that era picked by the slug hash (scifi -> cyber_world)."""
    text = (fields.get("world") or "").lower()
    for wid, keys in WORLD_KEYS:
        if text and any(k in text for k in keys.split("|")):
            return wid
    era = world_era(fields, year)
    text = " ".join(fields.get(f) or "" for f in ("genre_lens", "genre", "setting", "title")).lower()
    banned = OLD_LOOKS if era in ("modern", "scifi", "industrial") else NEW_LOOKS if era in (
        "tribal", "ancient", "medieval", "wuxia", "renaissance") else ()
    score = [(sum(k in text for k in keys.split("|")) if wid not in banned else 0, -i, wid)
             for i, (wid, keys) in enumerate(WORLD_KEYS)]
    best = max(score)
    if best[0]:
        return best[2]
    if era == "scifi":
        return "cyber_world"
    pool = [w for w in WORLDS if w not in banned]
    return pool[fnv1a32(slug.encode("utf-8")) % len(pool)]


def world_for(campaign_dir: str | Path) -> str:
    d = P(campaign_dir)
    m = _YEAR.search(engine_native.state_map(d, "STATE.md").get("world_date") or "")
    return world_from_fields(engine_native.state_map(d, "CAMPAIGN.md"), d.name, int(m.group(1)) if m else None)


# --- what the HUD shows ---------------------------------------------------------
def clean(v: str | None) -> str:
    """Strip [Tnnnn…] provenance tags."""
    return _TAG.sub("", v or "").strip()


def num(v: str | None) -> float | None:
    v = clean(v).replace(",", "")
    return float(v) if re.fullmatch(_NUM, v) else None


def short(v: str | None) -> str:
    """Banner form: tags stripped, cut at the first `;`, trailing `.` dropped."""
    return clean(v).split(";", 1)[0].strip().rstrip(".").strip()


def humanise(s: str) -> str:
    """Slugs -> Title Case ("cash_credits" -> "Cash Credits"); text with spaces stays as written."""
    s = clean(s)
    return s if " " in s else re.sub(r"[-_]+", " ", s).title().strip()


def present_seg(entry: str) -> str:
    """`present` entry: its first non-empty `@` segment, tags + list brackets / quotes stripped (the raw id / name)."""
    return next((x.strip(" []\"'") for x in clean(entry).split("@") if x.strip(" []\"'")), "")


def present_name(entry: str) -> str:
    """`present` entry: first non-empty `@` segment; an id (`npc:grizzled-dun`) goes through the name lookup
    (situation.name_of -> Grizzled Dun), a plain name is humanised."""
    from ..social.situation import name_of
    seg = present_seg(entry)
    return name_of(seg) if ":" in seg else humanise(seg)


def place(position: str) -> str:
    """`key=value` positions -> the `location` value (else the first pair's), `loc:`/`place:` dropped, humanised."""
    p = clean(position)
    if "=" not in p:
        return p
    pairs = [kv.split("=", 1) for kv in p.split(",") if "=" in kv]
    d = {k.strip().lower(): v.strip() for k, v in pairs}
    v = d.get("location") or pairs[0][1].strip()
    return humanise(re.sub(r"^(?:loc|place):", "", v, flags=re.I))


def place_keys(h: dict | None) -> list[str]:
    """Imported-art targets for the current place (player-assets.md), most specific first: the HUD place
    ("Castle Wolf, the gate") and its first comma part ("Castle Wolf" = the import dialog's pre-fill)."""
    p = short((h or {}).get("position"))
    return list(dict.fromkeys(k for k in (p, p.split(",")[0].strip()) if k))


def _slug(s: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", clean(s).lower()))


def spot(scene: str, position: str) -> list[str]:
    """The hero's sub-location as slugs: STATE `scene` + the position's standing / spot / area / room value."""
    p = clean(position)
    d = {k.strip().lower(): v.strip() for k, v in (kv.split("=", 1) for kv in p.split(",") if "=" in kv)}
    return [s for s in (_slug(x) for x in (scene, *(d.get(k, "") for k in ("standing", "spot", "area", "room"))))
            if s]


def with_hero(entries: list[str], scene: str, position: str) -> list[str]:
    """`present` entries that are with the hero. A split scene tags entries `npc:x@sub` (state-files.md); when some
    tag names the hero's own spot (scene / standing), tagged entries elsewhere are left out (the GM kept them on the
    roster after the hero moved on). No tag matches = the roster as written. Twin: rust hud::with_hero."""
    sp = [f"-{s}-" for s in spot(scene, position)]
    tags = [_slug(e.split("@", 1)[1]) if "@" in e and e.split("@", 1)[0].strip() else "" for e in entries]
    hit = [bool(t) and any(f"-{t}-" in s for s in sp) for t in tags]
    return [e for e, t, h in zip(entries, tags, hit) if h or not t] if any(hit) else entries


def where(game_dir, position: str, scene: str) -> str:
    """The HUD place: the world's own name for the STATE location (world.find, fuzzy: 'grande-market' -> 'Lanshan
    Grand Market'); a slug scene ('alley-shadow') is the hero's sub-location: another known place -> that place,
    else ', Alley Shadow' after the place. Twin: rust hud::where_."""
    from ..core.store import is_save
    shown = place(position)
    if not is_save(game_dir):
        return shown
    from ..world import world
    pid = world.find(game_dir, world.here(position)) if shown else ""
    row = world._row(game_dir.save, pid) if pid else None
    shown = (row or {}).get("name") or shown
    sub = clean(scene)
    if re.fullmatch(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", sub):
        spid = world.find(game_dir, sub)
        srow = world._row(game_dir.save, spid) if spid and spid != pid else None
        if srow and srow.get("name"):
            return srow["name"]
        if humanise(sub).lower() not in shown.lower():
            return f"{shown}, {humanise(sub)}" if shown else humanise(sub)
    return shown


def date(game_dir, st: dict) -> str:
    """world_date as the code clock renders it (one format: 'Year 1207 · 1/14 · 17:37'); a plain folder / a save
    with no clock yet: the STATE text without stray quotes. Twin: rust hud::date."""
    from ..core import clock
    from ..core.store import is_save
    raw = clean(st.get("world_date")).strip("\"'").strip()
    if is_save(game_dir) and (game_dir.save.meta("minute") or re.fullmatch(r"\d+", clean(st.get("absolute_day"))
                                                                         .strip("\"'"))):
        return clock.render(clock.now(game_dir), clock.calendar(game_dir))
    return raw


def fmt(v: float) -> str:
    return f"{int(v):,}" if v == int(v) else f"{v:,}"


def read(game_dir: Path) -> dict:
    st = engine_native.state_map(game_dir)
    camp = engine_native.state_map(game_dir, "CAMPAIGN.md")
    ch = engine_native.state_map(game_dir, "CHARACTER.md")
    title = camp.get("title")
    if not title:
        m = re.search(r"^#\s*CAMPAIGN\s*[—-]\s*(.+)$", engine_native.read(game_dir / "CAMPAIGN.md") or "", re.M)
        title = m.group(1).strip() if m else humanise(game_dir.name)
    hero = clean(ch.get("name")) or humanise(st.get("character_id", "")) or "Hero"
    info = next((clean(ch[k]) for k in ("role", "class", "archetype") if clean(ch.get(k))), clean(st.get("life_state")))
    turn = re.sub(r"\D", "", st.get("last_turn", ""))
    cid = clean(st.get("character_id"))
    me = {"protagonist", "hero", "pc", hero.lower(), cid.lower(), humanise(cid).lower()} - {""}
    pres = [(present_name(p), present_seg(p))
            for p in with_hero(clean(st.get("present")).split(","), st.get("scene", ""), st.get("position", ""))]
    hw = set(hero.lower().split())     # "Caelan" for "Prince Caelan Aurevane": part of the hero's name is the hero
    pres = [(n, seg) for n, seg in pres if n and n.lower() not in me and not set(n.lower().split()) <= hw]
    return {
        "title": clean(title), "hero": hero, "info": info,
        "tracks": parse_tracks(st.get("tracks", ""), camp.get("tracks", "")),
        "dp": num(st.get("dp")), "resources": parse_kv_numbers(st.get("resources", ""))[:3],
        "position": where(game_dir, st.get("position", ""), st.get("scene", "")), "scene": clean(st.get("scene")),
        "present": [n for n, _ in pres],
        "present_raw": [seg for _, seg in pres],          # §4.z: what the cast resolver reads
        "position_raw": clean(st.get("position")),
        "open_decision": clean(st.get("open_decision")), "world_date": date(game_dir, st),
        "backdrop": clean(st.get("backdrop")),
        "turn": f"T{int(turn):04d}" if turn else "",
    }


def diff(old: dict | None, new: dict) -> list[tuple]:
    """Juice events between two reads: ("drop"|"rise", name, old_value), ("dp",), ("wipe",)."""
    if not old:
        return []      # first read is the baseline
    ev = []
    before = {t.name: t.value for t in old["tracks"] if t.value is not None}
    for t in new["tracks"]:
        if t.value is not None and t.name in before and t.value != before[t.name]:
            ev.append(("drop" if t.value < before[t.name] else "rise", t.name, before[t.name]))
    if new["dp"] is not None and old["dp"] is not None and new["dp"] > old["dp"]:
        ev.append(("dp",))
    if (new["position"], new["scene"]) != (old["position"], old["scene"]):
        ev.append(("wipe",))
    return ev


# --- rendering -------------------------------------------------------------------
GRADIENTS = [
    (("health", "hp", "life", "vitality"), ("#d9534f", "#ff9a6b")),
    (("stress", "heat", "corruption", "fear"), ("#8e44ad", "#c9a0ff")),
    (("mana", "focus", "mp", "qi", "spirit"), ("#3a7bd5", "#6fb7ff")),
    (("stamina", "endurance", "morale", "team"), ("#3b9a5a", "#7fe3b0")),
    (("hunger", "fatigue"), ("#c98a2e", "#e0533d")),   # needs-rest.md: a FULL bar is bad (amber -> red)
]


def gradient(name: str) -> tuple[str, str]:
    n = name.lower()
    for keys, cols in GRADIENTS:
        if any(k in n for k in keys):
            return cols
    from ..power import power   # power-profiles.md: any genre's pool word (nerve, chakra, sanity...) by its pool role
    i = {"vital": 0, "strain": 1, "power": 2, "stamina": 3}.get(power.pool_role(n))
    return GRADIENTS[i][1] if i is not None else (theme.s("$lb-accent-dim"), theme.s("$lb-accent"))


def _lerp(a: str, b: str, t: float) -> str:
    ca, cb = (tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in (a, b))
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def _frac(v: float, mx: float | None) -> float:
    return 1.0 if not mx else max(0.0, min(1.0, v / mx))


def gauge(t: Track, width: int, ghost: float | None = None) -> Text:
    """Half-cell gauge: █ full, ▌ half, ░ empty (frame colour); ghost = old value in GHOST colour."""
    c0, c1 = gradient(t.name)
    halves = round(_frac(t.value, t.max) * width * 2)
    ghalves = round(_frac(ghost, t.max) * width * 2) if ghost is not None else 0
    out = Text()
    for i in range(width):
        col = _lerp(c0, c1, i / max(1, width - 1))
        h = halves - 2 * i
        if h >= 2:
            out.append("█", style=col)
        elif h == 1:
            out.append("▌", style=f"{col} on {GHOST}" if ghalves - 2 * i >= 2 else col)
        elif ghalves - 2 * i >= 2:
            out.append("█", style=GHOST)
        elif ghalves - 2 * i == 1:
            out.append("▌", style=GHOST)
        else:
            out.append("░", style=theme.s("$lb-frame"))
    return out


def wrap(text: str, width: int, lines: int) -> list[str]:
    w = textwrap.wrap(text, max(1, width)) or [""]
    if len(w) > lines:
        w = w[:lines]
        w[-1] = w[-1][:width - 1].rstrip() + "…"
    return w


def chips(entries: list[str], width: int, rows: int, dot: str | None = None, style: str = "") -> Text:
    """Wrap `● name` chips into at most `rows` lines."""
    lines: list[list[str]] = [[]]
    for e in entries:
        e = e if len(e) + 2 <= width else e[:width - 3] + "…"
        used = sum(len(c) + 2 for c in lines[-1]) + len(lines[-1])
        if lines[-1] and used + len(e) + 3 > width:
            if len(lines) == rows:
                break
            lines.append([])
        lines[-1].append(e)
    out = Text()
    for i, ln in enumerate(lines):
        if i:
            out.append("\n")
        for j, c in enumerate(ln):
            if j:
                out.append(" ")
            if dot:
                out.append("● ", style=dot)
                out.append(c, style=style)
            else:
                out.append(f" {c} ", style=style)
    return out


def vitals_text(h: dict, width: int, juice: dict[str, tuple[str, float, float]]) -> Text:
    """juice: track name -> (kind "drop"|"rise", old value, progress 0..1)."""
    out = Text()
    num_tracks = [t for t in h["tracks"] if t.value is not None]
    vm = {t.name: fmt(t.value) + (f"/{fmt(t.max)}" if t.max else "") for t in num_tracks}
    vw = max((len(s) for s in vm.values()), default=0)
    for t in num_tracks:
        if out:
            out.append("\n")
        kind, old, p = juice.get(t.name, ("", 0.0, 1.0))
        ghost = old + (t.value - old) * p if kind == "drop" else None
        row = Text()
        row.append(f"{t.name[:6].upper():<6} ", style=theme.s("bold $lb-text"))
        row.append("▕", style=theme.s("$lb-frame"))
        row.append_text(gauge(t, max(1, width - 6 - 1 - 2 - 1 - vw), ghost))
        row.append("▏", style=theme.s("$lb-frame"))
        row.append(f" {vm[t.name]:>{vw}}", style=theme.s("$lb-text"))
        if kind:
            row.stylize(f"on {FLASH_BAD if kind == 'drop' else FLASH_GOOD}")
        out.append_text(row)
    prose = [t.raw for t in h["tracks"] if t.value is None and t.raw]
    if prose:   # prose tracks: `;`-separated muted chips, max 2 lines
        if out:
            out.append("\n")
        out.append_text(chips([c.strip() for c in prose[0].split(";") if c.strip()], width, 2,
                              style=theme.s("$lb-muted on $lb-panel-hi")))
    if h["dp"] is not None:
        out.append(("\n" if out else "") + "◆ DP ", style=theme.s("bold $lb-accent"))
        out.append(fmt(h["dp"]), style=theme.s("$lb-text"))
    for k, v in h["resources"]:
        out.append(("\n" if out else "") + humanise(k) + " ", style=theme.s("$lb-muted"))
        out.append(fmt(v), style=theme.s("$lb-text"))
    if "in_hand" in h:   # inventory-and-skill-tree.md: the one "in hand" line
        item = h["in_hand"]
        out.append(("\n" if out else "") + ("◈ in hand " if item else "◈ "), style=theme.s("$lb-muted"))
        if len(item) > width - 10:
            item = item[:max(0, width - 11)] + "…"
        out.append(item or "empty hands", style=theme.s("bold $lb-accent" if item else "italic $lb-muted"))
    return out


def scene_text(h: dict, width: int) -> Text:
    out = Text()
    if h["position"]:
        out.append("\n".join(wrap(h["position"], width, 2)), style=theme.s("$lb-text"))
    if h["present"]:
        out.append("\n")
        out.append_text(chips(h["present"], width, 4, dot=theme.s("$lb-accent"), style=theme.s("$lb-text")))
    if h["open_decision"]:
        out.append("\n? ", style=theme.s("bold $lb-accent"))
        out.append("\n  ".join(wrap(h["open_decision"], width - 2, 3)), style=theme.s("italic $lb-muted"))
    return out


def compact_text(h: dict) -> Text:
    """1-row HUD for W < 100: first 3 numeric tracks as 5-cell mini gauges + DP."""
    parts = []
    for t in [t for t in h["tracks"] if t.value is not None][:3]:
        n = round(_frac(t.value, t.max) * 5)
        p = Text()
        p.append(("HP" if t.name in ("health", "hp") else t.name[:2].upper()) + " ", style=theme.s("bold $lb-text"))
        p.append("▰" * n, style=gradient(t.name)[1])
        p.append("▱" * (5 - n), style=theme.s("$lb-frame"))
        p.append(" " + fmt(t.value) + (f"/{fmt(t.max)}" if t.max else ""), style=theme.s("$lb-text"))
        parts.append(p)
    if h["dp"] is not None:
        parts.append(Text.assemble(("◆ DP ", theme.s("bold $lb-accent")), (fmt(h["dp"]), theme.s("$lb-text"))))
    return Text(" · ", style=theme.s("$lb-muted")).join(parts)


def bar_text(left: Text, right: str, width: int, right_style: str = ACCENT2) -> Text:
    """One row: left, then `right` right-aligned and truncated with … to the free room (hidden if < 8 cols)."""
    if left.cell_len > width:
        left = left[:max(0, width - 1)]
        left.append("…")
    free = width - left.cell_len - 3   # keep a 3-col gap between the two sides
    if free < 8:
        right = ""
    elif len(right) > free:
        right = right[:free - 1] + "…"
    out = left.copy()
    out.append(" " * max(0, width - left.cell_len - len(right)))
    out.append(right, style=right_style)
    out.no_wrap = True
    return out


# ---- the portrait panel (lpc-ui.md §3): the speaker's 64x96 figure at 1x, head to waist, never scaled
PORTRAIT_W = SIDEBAR_W - 4                 # 32 px = 32 cells inside the window's border + padding


def portrait_rows(main_h: int, kit: bool = False) -> int:
    """Half-block rows of portrait art for a main area (terminal minus bar, dock, keys) this tall. A kit figure
    (npckit / imported art, drawn ~2x an LPC body) gets up to 2x the rows so head-to-waist still fits at 1x."""
    if kit:
        return 24 if main_h >= 44 else 16 if main_h >= 36 else 12 if main_h >= 32 else 8
    return 16 if main_h >= 40 else 12 if main_h >= 32 else 8   # 1x always: a shorter terminal shows less body


def portrait_crop(rows, h_px: int, w: int = PORTRAIT_W):
    """h_px rows from the figure's first opaque row, w columns centred on its opaque pixels (None = clear)."""
    top = next((y for y, r in enumerate(rows) if any(r)), None)
    if top is None:
        return None
    body = [list(r) for r in rows[top:top + h_px]]
    xs = [x for r in body for x, c in enumerate(r) if c]
    x0 = max(0, min(len(rows[0]) - w, (min(xs) + max(xs) + 1 - w) // 2))
    out = [r[x0:x0 + w] + [None] * (w - len(r[x0:x0 + w])) for r in body]
    return out + [[None] * w for _ in range(h_px - len(out))]


def last_word(text: str, word: str) -> int:
    """Start of the last whole-word, case-sensitive `word` in text; -1 = none ("The elder" never hits "Elder")."""
    pos = text.rfind(word)
    while pos >= 0:
        a, b = text[pos - 1:pos], text[pos + len(word):pos + len(word) + 1]
        if not (a.isalnum() or b.isalnum()):
            return pos
        pos = text.rfind(word, 0, pos + len(word) - 1)   # a match starting before pos may still end inside this one
    return -1


def speaker(text: str, names) -> int:
    """Index of the present NPC named last in the GM's latest text (any name word of 3+ letters, whole word,
    case-sensitive); -1 = the hero."""
    best, at = -1, -1
    for i, n in enumerate(names):
        pos = max((last_word(text or "", w) for w in (n or "").split() if len(w) >= 3), default=-1)
        if pos > at:
            best, at = i, pos
    return best


def too_small(w: int, h: int) -> bool:
    return w < MIN_W or h < MIN_H


def too_small_text(w: int, h: int) -> Text:
    return Text.assemble(("ENLARGE THE TERMINAL\n", theme.s("bold $lb-accent")),
                         (f"need {MIN_W}×{MIN_H}, have {w}×{h}", theme.s("$lb-muted")), justify="center")


def demo() -> None:
    def tv(ts):
        return [(t.name, t.value, t.max) for t in ts]
    roster = ["npc:fat-bao@market", "npc:meek-sun@herb-stall", "npc:hollow-saint@alley-shadow", "npc:li"]
    assert with_hero(roster, "alley-shadow", "location=grande-market, standing=in alley shadow") == \
        ["npc:hollow-saint@alley-shadow", "npc:li"], "the hero moved on: the market cast stays behind"
    assert with_hero(roster, "the old mill", "location=mill") == roster, "no tag names the hero's spot: as written"
    assert where(Path("."), "location=grande-market", "alley-shadow") == "Grande Market"   # plain folder: no world
    assert tv(parse_tracks("health=8/8, stamina=10/10, focus=9/9", "")) == \
        [("health", 8, 8), ("stamina", 10, 10), ("focus", 9, 9)]
    assert tv(parse_tracks("health=4, stress=2", "health=5, stress=5")) == [("health", 4, 5), ("stress", 2, 5)]
    assert tv(parse_tracks("health=3", "{ health: 5, stress: 5 }")) == [("health", 3, 5)]
    t4 = parse_tracks("alive; latest exact health unspecified", "health=5")
    assert len(t4) == 1 and t4[0].value is None and t4[0].raw == "alive; latest exact health unspecified"
    assert tv(parse_tracks("health=2", "health=6, stamina=6, focus=6; each is remaining capacity…")) == [("health", 2, 6)]
    assert tv(parse_tracks("team=3", "team: max=5")) == [("team", 3, 5)]
    assert parse_kv_numbers("cash_credits=1706, bank_credits=5236, rent_prepaid_days=7.6, food_days=1.2") == \
        [("cash_credits", 1706), ("bank_credits", 5236), ("rent_prepaid_days", 7.6), ("food_days", 1.2)]
    assert parse_kv_numbers("Store balance confirmed in billions at T1716; subsequent exact balance unverified") == []
    # world_for
    assert len(WORLDS) == 10
    assert world_from_fields({"genre": "reincarnation fantasy / royal succession"}, "x") == "action_fantasy"
    assert world_from_fields({"genre_lens": "murim sect", "genre": "fantasy"}, "x") == "wuxia"
    assert world_from_fields({"world": "", "genre": "Cyberpunk noir"}, "x") == "cyber_world"
    assert world_from_fields({"title": "The Haunted Manor"}, "x") == "horror"
    # new genre lenses (2026-11-29) -> nearest look / era
    assert world_from_fields({"genre_lens": "xuanhuan"}, "x") == "wuxia"
    assert world_from_fields({"genre_lens": "educational", "genre": "Educational (kids)"}, "x") == "mystery"
    assert world_from_fields({"genre_lens": "urban-fantasy"}, "x") == "mystery"
    assert world_from_fields({"genre_lens": "gate-hunter"}, "x") == "regression"
    assert world_from_fields({"genre_lens": "villainess"}, "x") == "romance"
    assert world_from_fields({"genre_lens": "yokai"}, "x") == "horror"
    assert world_from_fields({"genre_lens": "arthurian"}, "x") == "action_fantasy"
    assert world_from_fields({"genre_lens": "espionage"}, "x") == "detective"
    assert world_from_fields({"genre_lens": "western"}, "x") == "crime"
    assert world_from_fields({"genre_lens": "dystopian"}, "x") == "cyber_world"
    assert world_from_fields({"genre": "military sci-fi"}, "x") == "cyber_world"
    assert world_from_fields({"genre_lens": "space-opera", "setting": "a solar system war"}, "x") == "cyber_world"
    assert world_era({"genre_lens": "gate-hunter"}) == world_era({"genre_lens": "urban-fantasy"}) == "modern"
    assert fnv1a32(b"") == 0x811C9DC5 and fnv1a32(b"a") == 0xE40C292C
    assert (dissolve_rank(0, 0), dissolve_rank(1, 0), dissolve_rank(0, 1)) == (60877, 60994, 36218)
    # lpc-everywhere bug: the 2149 tower save drew the castle knight ("fantasy" matched first)
    thw = {"genre": "Modern-world reincarnation; novel transmigration; tower progression fantasy; ensemble action drama"}
    assert world_from_fields(thw, "the-hundredth-wish", 2149) == "regression"
    assert world_from_fields({"genre": "space opera fantasy"}, "x", 2300) == "cyber_world"
    assert world_from_fields({"genre": "fantasy"}, "x", 2149) == "cyber_world"
    assert world_from_fields({"world": "detective", "genre": "fantasy"}, "x") == "detective"
    assert world_era({"genre": "cyberpunk"}) == "scifi" and world_era({}, 1950) == "modern"
    assert world_from_fields({}, "the-hundredth-wish") == WORLDS[fnv1a32(b"the-hundredth-wish") % 10]
    # display helpers
    assert clean("court [T2181 reconstructed] hall [T2668]") == "court hall"
    assert short("Asterian royal court. [T2668]") == "Asterian royal court" and short("a, b; c") == "a, b"
    assert present_name("npc:nella-saye@workshop [T0012]") == "Nella Saye"
    assert present_name("[\"npc:grizzled dun\"") == "Grizzled Dun" and present_name("npc:hollow-saint\"]") == "Hollow Saint"
    assert present_name("@protagonist@loc:x") == "Protagonist" and humanise("Jade Dominion") == "Jade Dominion"
    assert humanise("cash_credits") == "Cash Credits"
    assert place("location=loc:tower-007, posture=standing just inside") == "Tower 007"
    assert place("posture=standing, area=place:old-mill") == "Standing" and place("Royal court [T1]") == "Royal court"
    assert fmt(1706.0) == "1,706" and fmt(7.6) == "7.6"
    assert bar_text(Text("x" * 50), "right side", 30).cell_len == 30
    assert "right" not in bar_text(Text("x" * 25), "right side", 30).plain
    assert name_colour("Hale") == name_colour("HALE —") == name_colour("hale:") != name_colour("Doyle")
    # portrait (same vectors in hud.rs)
    o, X = None, (1, 2, 3)
    fig = [[o] * 64 for _ in range(96)]
    for y in range(40, 90):
        for x in range(20, 44):
            fig[y][x] = X
    c = portrait_crop(fig, 32)
    assert len(c) == 32 and all(len(r) == 32 for r in c) and c[0][4] == X and c[0][3] is None and c[0][27] == X
    assert c[0][28] is None and portrait_crop([[o] * 64] * 96, 32) is None
    edge = [[X if x < 6 and y > 80 else o for x in range(64)] for y in range(96)]
    e = portrait_crop(edge, 32)
    assert e[0][0] == X and e[0][6] is None and e[15] == [None] * 32      # clamped left, padded below
    assert speaker("Nella frowns. Hale laughs.", ["Nella Saye", "Hale"]) == 1
    assert speaker("Hale nods to Nella Saye.", ["Nella Saye", "Hale"]) == 0
    assert speaker("The wind howls.", ["Nella Saye"]) == -1 and speaker("", []) == -1
    assert speaker("The elder does not look up.", ["Elder Qing"]) == -1          # a title word, lower-case
    assert speaker("Saye's eyes narrow. Bramble burns.", ["Nella Saye", "Old Bram"]) == 0   # whole words only
    assert (portrait_rows(40), portrait_rows(32), portrait_rows(31)) == (16, 12, 8) and PORTRAIT_W == 32
    assert [portrait_rows(h, True) for h in (44, 36, 32, 31)] == [24, 16, 12, 8]
    assert [band_layout(w, None) for w in (99, 100)] == [True, False]          # New Game layout: hysteresis
    assert [band_layout(w, True) for w in (102, 103)] == [True, False] and [band_layout(w, False) for w in (97, 96)] == [False, True]
    print("hud ok — 7 parser vectors, world_for, display helpers, portrait, band hysteresis")


if __name__ == "__main__":
    demo()
