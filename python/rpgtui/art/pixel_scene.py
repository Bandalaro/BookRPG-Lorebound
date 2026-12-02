#!/usr/bin/env python3
"""
pixel_scene.py - load + render pixel-scene/1 JSON sprites in a terminal (truecolor, half-block).

Zero dependencies. Works standalone, or drop into Rich/Textual:

    from pixel_scene import Scene
    sc = Scene.load("sprites/horror.json")
    frame = sc.anim("quit").frames[0]
    lines = sc.ansi_lines(frame)          # list[str] with ANSI colour codes, 32 cols x 16 rows

CLI demo:
    python pixel_scene.py ../sprites/horror.json quit
    python pixel_scene.py ../sprites --all            # play every genre's 4 actions
    python pixel_scene.py ../sprites/romance.json settings --scale 2   # sprite only, chunkier
    python pixel_scene.py ../sprites/romance.json settings --no-bg      # sprite only

Backgrounds (../backgrounds/<genre>.json, 384x192 px; fit() / fit_crisp() to the cells) are picked up automatically:
    bg = Background.load("backgrounds/horror.json")
    grid = compose(bg, frame, cracked=c)  # sprite over bg, screen FX on the whole scene, c = crack latched
    lines = grid_ansi(grid)               # or grid_rich(grid) for Rich/Textual
    bg.tick(dt_ms)                        # advance the ambient loop
Keys while running settings demo: Ctrl+C to stop.
"""
import functools, os, random, sys, time, shutil
try:
    from . import artbin
except ImportError:                     # run as a plain script
    import artbin

UPPER = "▀"  # ▀  top pixel = fg, bottom pixel = bg
FULL = "█"

# ---------------------------------------------------------------------- quit wipes (twin: rust pixel_scene::wipe)
# A frame's screen_fx may hold "kind:N" (N = 0..100 progress) for the whole composed scene. Integer maths only,
# so both apps paint the same pixels at any grid size.
BLACK = (0, 0, 0)
FADES = {"fade_white": (255, 255, 255), "fade_black": BLACK, "fade_pink": (255, 196, 216)}
CURT = ((90, 15, 26), (122, 20, 36), (142, 26, 44), (201, 162, 39))   # velvet folds + gold fringe
PARTS = {"wipe_petals": ((255, 183, 197), (244, 143, 177), (255, 224, 232)),
         "wipe_leaves": ((88, 140, 60), (120, 170, 70), (196, 150, 60)),
         "wipe_ink": ((20, 18, 28), (34, 30, 44), (12, 10, 18)),
         "wipe_pixels": (BLACK, (10, 10, 14), (4, 4, 8))}
WIPES = set(FADES) | set(PARTS) | {"fade_bw", "fade_sepia", "tv_off", "iris", "letterbox", "curtain",
                                    "wipe_code", "split"}


def _h(a: int, b: int) -> int:
    """Cell hash 0..99 (same in rust)."""
    return ((a * 73856093) ^ (b * 19349663)) % 1000003 % 100


def _mix(p, q, n: int):
    return tuple(a + (b - a) * n // 100 for a, b in zip(p, q))


def wipe(px, kind: str, n: int):
    """One quit wipe at progress n (0..100) over a grid -> new grid. None px count as black."""
    h, w = len(px), len(px[0]) if px else 0
    g = [[p if p is not None else BLACK for p in row] for row in px]
    cy, cx = h // 2, w // 2
    if kind in FADES:
        t = FADES[kind]
        return [[_mix(p, t, n) for p in row] for row in g]
    if kind in ("fade_bw", "fade_sepia"):
        def grey(p):
            v = (p[0] * 299 + p[1] * 587 + p[2] * 114) // 1000
            return (v, v, v) if kind == "fade_bw" else (min(255, v * 112 // 100), v * 88 // 100, v * 62 // 100)
        return [[_mix(p, grey(p), n) for p in row] for row in g]
    if kind == "tv_off":                      # 0..50: squash to a bright line; 50..100: the line shrinks to a dot
        if n <= 50:
            half = cy * (50 - n) // 50
            out = []
            for y in range(h):
                if abs(y - cy) > half or half == 0:
                    out.append([BLACK] * w if abs(y - cy) > 0 else [_mix(p, (255, 255, 255), 70) for p in g[cy]])
                else:
                    sy = min(h - 1, max(0, cy + (y - cy) * cy // half))
                    out.append([_mix(p, (255, 255, 255), n) for p in g[sy]])
            return out
        half = cx * (100 - n) // 50
        return [[(240, 244, 255) if y == cy and abs(x - cx) <= half and n < 100 else BLACK for x in range(w)]
                for y in range(h)]
    if kind == "iris":                        # a circle closes on the centre
        rr = (cx * cx + cy * cy) * (100 - n) * (100 - n) // 10000 + 1
        return [[p if (x - cx) ** 2 + (y - cy) ** 2 < rr else BLACK for x, p in enumerate(row)]
                for y, row in enumerate(g)]
    if kind == "letterbox":                   # cinema bars close in from top and bottom
        bar = cy * n // 100 + (1 if n == 100 else 0)
        return [row if bar <= y < h - bar else [BLACK] * w for y, row in enumerate(g)]
    if kind == "curtain":                     # a velvet curtain drops from the top, gold fringe on its hem
        hem = h * n // 100
        return [[CURT[3] if y == hem - 1 and n < 100 else
                 (CURT[0] if x % 6 == 0 else CURT[1] if x % 6 in (1, 5) else CURT[2]) if y < hem else p
                 for x, p in enumerate(row)] for y, row in enumerate(g)]
    if kind == "split":                       # the picture slides apart at the middle, black between
        off = cx * n // 100
        return [[(row[x + off] if x + off < cx else BLACK) if x < cx else
                 (row[x - off] if x - off >= cx else BLACK) for x in range(w)] for row in g]
    if kind == "wipe_code":                   # green code rain falls column by column
        out = [row[:] for row in g]
        for x in range(w):
            reach = (h + h // 2) * n // 100 - _h(x // 2, 7) * h // 200
            for y in range(max(0, min(h, reach))):
                lead = reach - 1 - y
                out[y][x] = (190, 255, 210) if lead == 0 else (0, 220, 110) if lead < 4 or _h(x, y) < 30 else (0, 70, 36)
        return out
    cols = PARTS[kind]                        # particle wipes: 4-px cells, a ragged front sweeping the screen
    k = 4
    md = cx * cx + cy * cy + 1

    def front(x, y):                          # 0..60: when the front reaches this px
        if kind == "wipe_petals":             # diagonal from the top-left
            return (x + 2 * y) * 60 // (w + 2 * h)
        if kind == "wipe_leaves":             # blown in from the right
            return (w - 1 - x) * 60 // w
        if kind == "wipe_ink":                # spreads out from the centre
            return ((x - cx) ** 2 + (y - cy) ** 2) * 60 // md
        return 0                              # wipe_pixels: anywhere, in hashed order
    span = 40 if kind != "wipe_pixels" else 100
    return [[cols[_h(x // k, y // k + 31) % 3] if front(x, y) + _h(x // k, y // k) * span // 100 < n else p
             for x, p in enumerate(row)] for y, row in enumerate(g)]


def _rgb(h):
    h = h.lstrip('#')
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


class Frame:
    __slots__ = ("ms", "screen_fx", "say", "px", "focus")

    def __init__(self, d, pal, raw=b""):
        self.ms = d["ms"]
        self.screen_fx = d.get("screen_fx", [])
        self.say = d.get("say")
        self.focus = d.get("focus", False)   # close-up frame: dim the background behind it
        self.px = artbin.grid(d, raw, pal)


class Anim:
    def __init__(self, d, pal, raw=b""):
        self.loop = d.get("loop", False)
        self.frames = [Frame(f, pal, raw) for f in d["frames"]]


class Scene:
    def __init__(self, data, raw=b""):
        self.data = data
        self.id = data["id"]
        self.title = data["title"]
        self.character = data["character"]
        self.dialogue = data["dialogue"]
        pal = [_rgb(c) for c in data["palette"]]
        self.anims = {k: Anim(v, pal, raw) for k, v in data["animations"].items()}

    @classmethod
    def load(cls, path):
        return cls(*artbin.load(path))

    def anim(self, name):
        return self.anims[name]

    def quits(self):
        """Every quit animation: "quit", then "quit_2", "quit_3", ... (the title picks one at random)."""
        return sorted((k for k in self.anims if k == "quit" or k.startswith("quit_")),
                      key=lambda k: int(k[5:]) if k[5:].isdigit() else 1)

    # --------------------------------------------------------------- render
    @staticmethod
    def apply_fx(px, fx, seed=0, bg=None):
        """Return a new pixel grid with frame-level screen FX baked in (tints, invert, static...)."""
        rnd = random.Random(seed)
        out = []
        for y, row in enumerate(px):
            r = []
            for x, p in enumerate(row):
                if p is None:
                    p = bg
                if p is not None:
                    if "red_tint" in fx:
                        p = (int(p[0] * .7 + 150 * .3), int(p[1] * .7), int(p[2] * .7 + 20 * .3))
                    if "dim" in fx or "flicker" in fx:
                        p = tuple(int(v * .6) for v in p)
                    if "invert" in fx:
                        p = tuple(255 - v for v in p)
                    if "flash" in fx:
                        p = tuple(int(v * .45 + 255 * .55) for v in p)
                if "static" in fx and rnd.random() < .08:
                    v = rnd.choice((60, 120, 190, 240)); p = (v, v, v)
                r.append(p)
            if "glitch" in fx and rnd.random() < .18:
                k = rnd.randint(-3, 3)
                r = r[-k:] + r[:-k] if k else r
            out.append(r)
        for name in fx:                       # quit-sequence wipes: "name:N", N = progress 0..100
            kind, _, n = name.partition(":")
            if n.isdigit() and kind in WIPES:
                out = wipe(out, kind, min(100, int(n)))
        return out

    def ansi_lines(self, frame, scale=1, bg=None, fx=True, seed=0):
        """32x32 pixels -> 16 rows of half-blocks (scale=1) or 32 rows x 64 cols of full blocks (scale=2)."""
        px = self.apply_fx(frame.px, frame.screen_fx if fx else [], seed, bg) if fx else frame.px
        if "blackout" in (frame.screen_fx if fx else []):
            px = [[p if p is not None else (0, 0, 0) for p in row] for row in px]
        lines = []
        if scale == 2:
            for row in px:
                s = []
                for p in row:
                    s.append("  " if p is None else "\x1b[38;2;%d;%d;%dm%s" % (*p, FULL * 2))
                    if p is None:
                        s[-1] = "\x1b[0m  "
                lines.append("".join(s) + "\x1b[0m")
        else:
            for y in range(0, len(px), 2):
                s = []
                for x in range(len(px[y])):
                    t, b = px[y][x], px[y + 1][x]
                    if t is None and b is None:
                        s.append("\x1b[0m ")
                    elif t is None:
                        s.append("\x1b[0m\x1b[38;2;%d;%d;%dm▄" % b)
                    elif b is None:
                        s.append("\x1b[0m\x1b[38;2;%d;%d;%dm%s" % (*t, UPPER))
                    else:
                        s.append("\x1b[38;2;%d;%d;%dm\x1b[48;2;%d;%d;%dm%s" % (*t, *b, UPPER))
                lines.append("".join(s) + "\x1b[0m")
        if fx and "shake" in frame.screen_fx:
            pad = " " * random.Random(seed).choice((0, 2))
            lines = [pad + ln for ln in lines]
        return lines


class Player:
    """Frame clock you can tick from any event loop (Textual set_interval, asyncio, etc.)."""

    def __init__(self, scene, name):
        self.scene, self.name = scene, name
        self.a = scene.anim(name)
        self.i, self.t, self.done = 0, 0, False
        self._first = self.frame.say  # dialogue on frame 0, delivered on the first tick

    @property
    def frame(self):
        return self.a.frames[self.i]

    def tick(self, dt_ms):
        """Advance by dt_ms. Returns the new 'say' line when a frame with dialogue starts, else None."""
        if self.done:
            return None
        self.t += dt_ms
        said, self._first = self._first, None
        while self.t >= self.frame.ms:
            self.t -= self.frame.ms
            if self.i + 1 < len(self.a.frames):
                self.i += 1
            elif self.a.loop:
                self.i = 0
            else:
                self.done = True
                break
            said = self.frame.say or said
        return said


# ------------------------------------------------------------------ backgrounds
class Background:
    """pixel-bg/1: 96x48 looping ambient background with a sprite anchor."""

    def __init__(self, data, raw=b""):
        self.id = data["id"]
        self.w, self.h = data["width"], data["height"]
        self.anchor = (data["sprite_anchor"]["x"], data["sprite_anchor"]["y"])
        pal = [_rgb(c) for c in data["palette"]]
        self.frames = []
        for f in data["frames"]:
            self.frames.append((f["ms"], artbin.grid(f, raw, pal)))
        self.i, self.t = 0, 0
        co = data.get("crack_overlay")
        self.crack = None
        if co:
            cp = [_rgb(c) for c in co["palette"]]
            self.crack = artbin.grid(co, raw, cp)

    @classmethod
    def load(cls, path):
        return cls(*artbin.load(path))

    @property
    def px(self):
        return self.frames[self.i][1]

    def tick(self, dt_ms):
        self.t += dt_ms
        while self.t >= self.frames[self.i][0]:
            self.t -= self.frames[self.i][0]
            self.i = (self.i + 1) % len(self.frames)


def compose(bg, frame, anchor=None, fx=True, seed=0, cracked=False):
    """Sprite frame over background -> full pixel grid with the frame's screen FX applied to the whole scene.
    cracked=True draws the background's cracked-glass overlay on top (latch it after a "crack" frame)."""
    ax, ay = anchor or bg.anchor
    fxs = frame.screen_fx if fx else []
    if "blackout" in fxs:
        grid = [[(0, 0, 0)] * bg.w for _ in range(bg.h)]
    else:
        k = .45 if getattr(frame, "focus", False) else 1.0
        grid = [[(int(p[0] * k), int(p[1] * k), int(p[2] * k)) for p in row] for row in bg.px] if k != 1.0             else [list(row) for row in bg.px]       # 384x192: the copy, not 73k tuples, at 16 fps
    for y, row in enumerate(frame.px):
        for x, p in enumerate(row):
            if p is not None and 0 <= ay + y < bg.h and 0 <= ax + x < bg.w:
                grid[ay + y][ax + x] = p
    if cracked and bg.crack:
        for y, row in enumerate(bg.crack):
            for x, p in enumerate(row):
                if p is not None:
                    grid[y][x] = p
    return Scene.apply_fx(grid, fxs, seed) if fx and fxs else grid


def fit(px, max_cols, max_rows):
    """Resample a pixel grid to fit max_cols x max_rows half-block cells, keeping aspect.
    Bigger room -> whole-number upscale; smaller -> nearest-neighbour downscale: every target px is the real
    centre px of the source block it covers (never averaged or blurred; test-issues round 1 "Blur: shared fit").
    Runtime only; the asset files are never changed. Height stays even.
    Twin of rust pixel_scene::fit — keep the integer maths identical."""
    h, w = len(px), len(px[0])
    s = min(max_cols / w, (max_rows * 2) / h)
    if s >= 1:
        s = int(s)
    nw, nh = max(1, int(w * s)), max(2, int(h * s) // 2 * 2)
    if (nw, nh) == (w, h):
        return px
    xs = [min(w - 1, (2 * x + 1) * w // (2 * nw)) for x in range(nw)]
    return [[r[x] for x in xs] for r in (px[min(h - 1, (2 * y + 1) * h // (2 * nh))] for y in range(nh))]


def fit_crisp(px, max_cols, max_rows):
    """fit(), preferring a whole-number downscale: when the picture must shrink, the smallest n that divides both
    sides and fits (every target px = the centre px of one n x n block: an even pixel grid) wins if it is at
    least 7/8 of the width fit() would give; else fit(). Twin of rust pixel_scene::fit_crisp (integer maths)."""
    h, w = len(px), len(px[0])
    if w <= max_cols and h <= 2 * max_rows:
        return fit(px, max_cols, max_rows)
    n = max(-(-w // max_cols), -(-h // (2 * max_rows)))
    while w % n or h % (2 * n):
        n += 1
        if n > w:
            return fit(px, max_cols, max_rows)
    if 8 * (w // n) >= 7 * min(max_cols, w * 2 * max_rows // h):
        return fit(px, w // n, h // (2 * n))
    return fit(px, max_cols, max_rows)


def grid_ansi(px, shake=False, seed=0):
    """Any pixel grid (even height) -> half-block ANSI lines."""
    lines = []
    for y in range(0, len(px) - 1, 2):
        s = []
        for x in range(len(px[y])):
            t, b = px[y][x], px[y + 1][x]
            if t is None and b is None:
                s.append("\x1b[0m ")
            elif t is None:
                s.append("\x1b[0m\x1b[38;2;%d;%d;%dm\u2584" % b)
            elif b is None:
                s.append("\x1b[0m\x1b[38;2;%d;%d;%dm%s" % (*t, UPPER))
            else:
                s.append("\x1b[38;2;%d;%d;%dm\x1b[48;2;%d;%d;%dm%s" % (*t, *b, UPPER))
        lines.append("".join(s) + "\x1b[0m")
    if shake:
        pad = " " * random.Random(seed).choice((0, 1, 2))
        lines = [(pad + ln) for ln in lines]
    return lines


def grid_rich(px):
    """Any pixel grid -> rich.text.Text (half-block). Runs of equal cells share one span and one cached Style
    (render-performance.md: a Style per cell made every frame slow); the cells are the same as before."""
    from rich.text import Span, Text
    plain, spans, pos = [], [], 0
    for y in range(0, len(px) - 1, 2):
        start, key = pos, None
        for t, b in zip(px[y], px[y + 1]):
            k = (None, None) if t is None and b is None else (b, None) if t is None else (t, b)
            if k != key:
                if key is not None and key != (None, None) and pos > start:
                    spans.append(Span(start, pos, _half_style(key)))
                start, key = pos, k
            plain.append(" " if t is None and b is None else "▄" if t is None else UPPER)
            pos += 1
        if key is not None and key != (None, None) and pos > start:
            spans.append(Span(start, pos, _half_style(key)))
        if y < len(px) - 2:
            plain.append("\n")
            pos += 1
    return Text("".join(plain), spans=spans)


@functools.lru_cache(maxsize=65536)
def _half_style(k):
    from rich.color import Color
    from rich.style import Style
    fg, bg = k
    return Style(color=Color.from_rgb(*fg), bgcolor=Color.from_rgb(*bg) if bg else None)


def find_background(sprite_path):
    """sprites/x.json -> backgrounds/x.json if it exists."""
    d = os.path.dirname(os.path.abspath(sprite_path))
    p = os.path.join(os.path.dirname(d), "backgrounds", os.path.basename(sprite_path))
    return Background.load(p) if os.path.exists(p) else None


# ------------------------------------------------------------------ CLI demo
def _play(scene, name, scale=1, settings_loops=2, bg=None):
    a = scene.anim(name)
    out = sys.stdout
    cols = shutil.get_terminal_size((80, 24)).columns
    caption = ""
    crack = False
    loops = settings_loops if a.loop else 1
    out.write("\x1b[?25l\x1b[2J")
    try:
        for L in range(loops):
            for i, f in enumerate(a.frames):
                if f.say:
                    caption = f.say
                if "crack" in f.screen_fx:
                    crack = True
                left = f.ms
                while left > 0:
                    step = min(left, 60) if bg else left
                    if bg:
                        lines = grid_ansi(compose(bg, f, seed=i + L * 31 + left, cracked=crack), "shake" in f.screen_fx, left)
                    else:
                        lines = scene.ansi_lines(f, scale, seed=i + L * 31)
                    out.write("\x1b[H")
                    out.write(f"\x1b[1m {scene.title}\x1b[0m  \x1b[2m{scene.character} - {name.replace('_', ' ')}\x1b[0m\x1b[K\n\n")
                    for ln in lines:
                        out.write("  " + ln + "\x1b[K\n")
                    out.write("\x1b[K\n")
                    cap = f'  "{caption}"' if caption else ""
                    out.write("\x1b[38;2;255;230;180m" + cap[:cols - 1] + "\x1b[0m\x1b[K\n")
                    out.write(("  \x1b[38;2;200;220;255m[the glass is cracked]\x1b[0m" if crack else "") + "\x1b[K\n")
                    out.flush()
                    time.sleep(step / 1000)
                    if bg:
                        bg.tick(step)
                    left -= step
            if a.loop:
                lines_ = scene.dialogue["settings"]["idle"]
                caption = lines_[L % len(lines_)]
        time.sleep(.6)
    finally:
        out.write("\x1b[0m\x1b[?25h")
        out.flush()


def main(argv):
    if not argv:
        print(__doc__); return
    scale = 2 if "--scale" in argv and argv[argv.index("--scale") + 1] == "2" else 1
    use_bg = "--no-bg" not in argv and scale == 1
    path = argv[0]
    if "--all" in argv or os.path.isdir(path):
        files = sorted(os.path.join(path, f) for f in os.listdir(path) if f.endswith(".json"))
        for fp in files:
            sc = Scene.load(fp)
            bg = find_background(fp) if use_bg else None
            for n in ("new_game", "load_game", "settings", "quit"):
                _play(sc, n, scale, 1, bg)
        return
    sc = Scene.load(path)
    bg = find_background(path) if use_bg else None
    names = [a for a in argv[1:] if not a.startswith("--") and a != "2"] or ["new_game", "load_game", "settings", "quit"]
    for n in names:
        _play(sc, n, scale, bg=bg)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        sys.stdout.write("\x1b[0m\x1b[?25h\n")
