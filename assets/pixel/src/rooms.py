"""Location backdrop composer (docs/features/room-composer.md). No genre input: the look comes from words.

    backdrop(world_key, place_id, kind, place_words, world_words=(), faction_id=None, faction_words=(), t=0)
        -> 384x192 lib.Canvas, the same pixel-bg/1 content stage.py's functions return (FLOOR_Y 180, 4-frame loop)
    plan(...same...) -> {'kind', 'recipe', 'seed', 'faction_seed', 'colours', 'parts': [[slot, part, flip, dx, dy]]}

Three phases (after Shattered Pixel Dungeon's level builder):
  1 INITIALIZE  kind (given, or inferred from the place's words) -> candidate recipes -> one, by the words
  2 BUILD       the recipe's layout by seed: interior (wall | centre piece or high + low | big L/R) or exterior
                (sky | far | mid | bays | frame), preferring a layout that has room for what the words name
  3 PAINT       every slot filled from the part kit by the words: recipe pool + parts the words name, scored, seeded

Two halves, on purpose:
  * RUNTIME (first section) - integer-only, reads rooms/atlas.json + rooms/vocab.json and nothing else. This is what
    the Textual and ratatui apps port.
  * BAKE + PROOF (the rest) - runs the drawing code in room_kit*.py offline, freezes every part into palette-indexed
    layers, writes the two JSON files, the preview sheets and test_vectors.json.

CLI:  python rooms.py bake | check | counts | catalogue | proof | census [n] | vectors | save <game dir>
"""
import base64, hashlib, json, os, re, sys

import livery
import wordread as WR        # THE word reader, shared with the NPC kit and the apps
from livery import fnv1a32, fmix32

BW, BH, FLOOR_Y, FRAMES = 384, 192, 180, 4
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ATLAS_PATH, VOCAB_PATH, VEC_PATH = f'{ROOT}/rooms/atlas.json', f'{ROOT}/rooms/vocab.json', f'{ROOT}/rooms/test_vectors.json'


# ============================================================ runtime (port this section)
def pick(seed: int, key: str, n: int) -> int:
    """Slot choice. Keyed by name, so adding / reordering slots never reshuffles the others."""
    return fmix32(seed ^ fnv1a32(key.encode('utf-8'))) % n


def words(text) -> list:
    """Base tokens (wordread.tokenize = the app's looks.tokenize): fold, lower-case, split, drop short and stop words."""
    return [t for x in WR._strings(text) for t in WR.tokenize(x)]


lookup = WR.lookup      # exact, then syn, then the same without a trailing 'es', then without a trailing 's'


def read(V, text, world=False):
    """THE tokenizer (wordread.read with this kit's tables) -> (tags in order, repeats kept; removed tags).
    world=True resolves the ambience: a bare "fantasy" loses to modern / cyber words."""
    return WR.read(text, V['_tags'], V['syn'], V['_stop'], (), V['_amb'] if world else ())


def tags(V, text, world=False) -> list:
    """read() without the repeats."""
    out = []
    for t in read(V, text, world)[0]:
        if t not in out:
            out.append(t)
    return out


def dominant(V, kind, ts) -> list:
    """A country or a city is one calm establishing view, drawn from its few dominant words and not from every noun
    in its description: of the tags that can shape a view (the style / subject words of the kind's recipes, and what
    sky and far parts are), the most named first, ties in text order, at most view.max."""
    ok, cnt, first = V['_view'][kind], {}, {}
    for i, t in enumerate(ts):
        cnt[t] = cnt.get(t, 0) + 1
        first.setdefault(t, i)
    return sorted((t for t in cnt if t in ok), key=lambda t: (-cnt[t], first[t]))[:V['view']['max']]


def broaden(V, ts) -> list:
    out = []
    for t in ts:
        for b in V['broad'].get(t, ()):
            if b not in ts and b not in out:
                out.append(b)
    return out


def resolve_kind(V, kind, place_id, place_words) -> str:
    """Phase 1a. `kind` (default: the place id's prefix, 'city:larkspur' -> city) wins when it is a kind id or holds a
    kind word. Else the place id read backwards (names put the head last: 'harbor-hospital'), then the words in
    order: the first strong kind word wins; weak ones (court, yard, town ...) only when nothing strong turns up."""
    if not kind and ':' in place_id:
        kind, place_id = place_id.split(':', 1)
    k = re.sub(r'[^a-z0-9]+', '_', (kind or '').lower()).strip('_')
    if k in V['kinds']:
        return k
    for w in WR.plain(kind):
        k = lookup(w, V['kinds'], V['kind_syn'])
        if k:
            return k
    weak = None
    for ws in (WR.plain(place_id)[::-1], WR.plain(place_words)):
        for w in ws:
            k = None if w in V['_stop'] else lookup(w, V['kinds'], V['kind_syn'])
            if k and w not in V['_weak']:
                return k
            weak = weak or k
    return weak or V['kind_default']


def _score(V, ptags, sets):
    P, Pb, W, Wb = sets
    w = V['weights']
    return sum(w['place'] if t in P else w['place_broad'] if t in Pb else w['world'] if t in W else w['world_broad'] if t in Wb else 0
               for t in ptags)


def choose_recipe(V, kind, sets, seed) -> str:
    """Phase 1b. Score = style tags hit + 2 x subject ('about') tags hit; the subject only counts for a recipe whose
    style the words hit, or that is the kind's first (default) recipe - so a jade-sect market never turns up in a
    world that never said anything eastern. Wide kinds (country, city, wild): every recipe but the specialists
    (special: the eastern / neon-only ones) counts its subject, and ties go by seed.
    The WORLD's words set the style; what a single place IS comes from its own words only: "corporate towers" in a
    world's description never turns its guild hall or its dungeon tower into a corporate lobby. Only a wide kind (a
    whole city, a country) takes its subject from the world's words as well."""
    group, wide = V['kinds'][kind], kind in V['kind_spread']
    own = sets if wide else (sets[0], sets[1], (), ())
    sc = []
    for i, r in enumerate(group):
        st = _score(V, V['recipes'][r]['style'], sets)
        sc.append(st + (2 * _score(V, V['recipes'][r]['about'], own) if st or i == 0 or (wide and not V['recipes'][r]['special']) else 0))
    best = [r for r, s in zip(group, sc) if s == max(sc)]
    return best[pick(seed, 'recipe', len(best))] if wide else best[0]


def _pool(A, V, slot, sets, owned, no=(), view=False, home=()):
    """Phase 3 for one slot -> the options still in the running (best score; all of them when nothing scores).
    no = removed tags ("no fireplace"): parts that ARE one of them leave the pool, unless that empties it.
    view = a calm establishing view: only sky and far parts are pulled in by name.
    home = the ambiences at home here (the world's and the place's, and their neighbours): a part that belongs only
    to others (a suit of armour beside trams) leaves the pool, unless the words name it or that empties the pool."""
    opts = list(slot['pick'])
    first = next(o for o in opts if o)
    kind = A['parts'][first[0]]['kind']
    P = sets[0]
    if P and kind in (V['view']['pull'] if view else V['pull']) and slot.get('by') != 'faction':   # parts the words name, from the whole kit
        have = {o[0] for o in opts if o}
        for pid in A['_by_kind'][kind]:
            if pid not in have and any(t in P for t in A['parts'][pid]['obj']):
                opts.append([pid, first[1], first[2], first[3]])
    for bad in ((lambda p: any(t in no for t in p['obj'])) if no else None,
                (lambda p: p['_amb'] and not p['_amb'] & home and not any(t in P for t in p['obj'])) if home else None):
        if bad:
            ok = [o for o in opts if not o or not bad(A['parts'][o[0]])]
            if any(ok):
                opts = ok
    sc = []
    for o in opts:
        if not o:
            sc.append(0)
            continue
        ts = A['parts'][o[0]]['tags']
        sc.append(_score(V, ts, sets) + (V['weights']['faction_part'] if owned and 'faction' in ts else 0))
    mx = max(sc)
    if mx == 0:
        return opts, 0
    keep = [o for o, s in zip(opts, sc) if s == mx]
    if mx < V['weights']['place'] and None in opts:                    # only a vague match: 'nothing' stays possible
        keep.append(None)
    return keep, mx


def picks(A, V, rid, seed, sets, fseed=None, ftags=(), no=(), view=False, home=()):
    """Phases 2 + 3 -> [(slot name, option | None)]. option = [part id, flip (0 as drawn, 1 mirrored, 2 both), dx, dy]."""
    rec = V['recipes'][rid]
    owned = fseed is not None
    lays = [[(s, _pool(A, V, s, sets, owned, no, view, home)) for s in lay] for lay in rec['layouts']]
    hit = [sum(1 for _, (_, mx) in lay if mx >= V['weights']['place']) for lay in lays]
    lays = [lay for lay, h in zip(lays, hit) if h == max(hit)]         # BUILD: the layout with room for the words
    lay = lays[pick(seed, f'{rid}/layout', len(lays))]
    out, by_name = [], {}
    for s, (keep, _) in lay:
        if s.get('by') == 'faction':                 # same faction -> same banner + emblem in every place it owns
            opts = s['pick']
            if s['name'] == 'emblem' and ftags:      # an emblem the faction's words name
                named = [o for o in opts if any(t in ftags for t in A['parts'][o[0]]['tags'])]
                opts = named or opts
            if s['name'] == 'emblem' and len(opts) == len(s['pick']):     # none named: a plain one (claws and eyes are asked for)
                opts = [o for o in opts if o[0] in V['emblem_plain']] or opts
            n = len(opts) + (1 if not owned and s.get('optional') else 0)
            i = pick(fseed if owned else seed, f"faction/{s['name']}", n)
            o = opts[i] if i < len(opts) else None
            if s.get('owned') and not owned:
                o = None
        else:
            i = pick(seed, f"{rid}/{s['name']}", len(keep))
            o = keep[i]
            d = by_name.get(s.get('distinct'))
            if o and d and o[0] == d[0]:             # e.g. right big piece must differ from the left one
                o = keep[(i + 1) % len(keep)]
                if o and o[0] == d[0]:
                    o = None
        if s.get('needs') and not by_name.get(s['needs']):   # emblem only on a banner
            o = None
        if view and s['name'] not in V['view']['slots']:     # establishing view: no street furniture, vehicles, frames
            o = None
        by_name[s['name']] = o
        out.append((s['name'], o))
    return out


def plan(A, V, world_key, place_id, kind=None, place_words=(), world_words=(), faction_id=None, faction_words=()):
    """Everything about a place's backdrop except the pixels. Same inputs -> same plan, forever."""
    seed = fnv1a32(f'{world_key}|{place_id}'.encode('utf-8'))
    fseed = livery.faction_seed(world_key, faction_id) if faction_id else None
    (P, NO), W = read(V, place_words), tags(V, world_words, world=True)
    kid = resolve_kind(V, kind, place_id, place_words)
    view = kid in V['view']['kinds']
    P = dominant(V, kid, P) if view else [t for i, t in enumerate(P) if t not in P[:i]]
    home = {t for t in W + P if t in V['_amb']}
    home |= {n for a in home for n in V['amb_near'][a]}
    W = [t for t in W if t not in P]
    sets = (set(P), set(broaden(V, P)), set(W), set(broaden(V, W)) - set(P))
    rid = choose_recipe(V, kid, sets, seed)
    fw = words(faction_words) + ([] if faction_words else words(faction_id))
    col = livery.colours(seed if fseed is None else fseed, fw)
    parts = [[n] + o for n, o in picks(A, V, rid, seed, sets, fseed, set(tags(V, faction_words or faction_id or '')), set(NO), view, home) if o]
    return {'kind': kid, 'recipe': rid, 'seed': seed, 'faction_seed': fseed, 'colours': col, 'tags': P, 'no': NO, 'view': view,
            'world_tags': W, 'parts': parts}


def _unlz(b: bytes) -> bytearray:
    """c < 128: c + 1 literal bytes follow. c >= 128: copy (c & 127) + 3 bytes from `offset` back (2 bytes, LE)."""
    out, i = bytearray(), 0
    while i < len(b):
        c = b[i]
        if c < 128:
            out += b[i + 1:i + 2 + c]
            i += 2 + c
        else:
            off = b[i + 1] | b[i + 2] << 8
            for _ in range((c & 127) + 3):
                out.append(out[-off])
            i += 3
    return out


def _decode(A, pid):
    """part -> (x, y, w, h, pal, frames[bytes w*h of palette indices]), cached.
    pal entry: None (index 0, clear) | (r, g, b, a) | 0..2 (faction colour K1 / K2 / K3)."""
    p = A['parts'][pid]
    if '_dec' not in p:
        pal = [None] + [int(e[1]) - 1 if e[0] == 'K' else tuple(int(e[i:i + 2], 16) for i in (0, 2, 4, 6)) for e in p['pal'][1:]]
        raw, n = _unlz(base64.b64decode(p['d'])), p['w'] * p['h']
        p['_dec'] = (p['x'], p['y'], p['w'], p['h'], pal, [raw[k * n:(k + 1) * n] for k in range(p['n'])])
    return p['_dec']


def _blit(px, part, t, flip, dx, dy, kc):
    x0, y0, w, h, pal, frames = part
    pal = [kc[e] + (255,) if isinstance(e, int) else e for e in pal]
    fr = frames[t % len(frames)]
    for j in range(h):
        y = y0 + j + dy
        if not 0 <= y < BH:
            continue
        out, base = px[y], j * w
        for i in range(w):
            v = fr[base + i]
            if not v:
                continue
            p = pal[v]
            x = (BW - 1 - (x0 + i) if flip else x0 + i) + dx
            if not 0 <= x < BW:
                continue
            a = p[3]
            if a == 255:
                out[x] = p[:3]
            else:
                d = out[x]
                out[x] = tuple((d[k] * (255 - a) + p[k] * a + 127) // 255 for k in range(3))


def _rgb(hx):
    return tuple(int(hx[i:i + 2], 16) for i in (1, 3, 5))


def render(A, pl, t=0):
    """plan -> 384x192 rows of (r, g, b). Pure integer; identical in any language.
    Faction colours: K1 = primary, K2 = accent, K3 = primary * 5 // 8 (its shade)."""
    px = [[(0, 0, 0)] * BW for _ in range(BH)]
    k1 = _rgb(pl['colours']['primary'])
    kc = [k1, _rgb(pl['colours']['accent']), tuple(c * 5 // 8 for c in k1)]
    for _, pid, flip, dx, dy in pl['parts']:
        part = _decode(A, pid)
        if flip != 1:
            _blit(px, part, t, 0, dx, dy, kc)
        if flip:
            _blit(px, part, t, 1, -dx, dy, kc)
    return px


def load():
    """(atlas, vocab) from rooms/*.json with the lookup sets a port would build once."""
    A, V = json.load(open(ATLAS_PATH)), json.load(open(VOCAB_PATH))
    return _index(A, V)


def _index(A, V):
    V['_stop'], V['_tags'], V['_weak'], V['_amb'] = set(V['stop']), set(V['tags']), set(V['kind_weak']), set(V['ambience'])
    A['_by_kind'] = {}
    for pid in sorted(A['parts']):
        p = A['parts'][pid]
        A['_by_kind'].setdefault(p['kind'], []).append(pid)
        p['_amb'] = {a for t in p['tags'] for a in [t] + V['broad'].get(t, []) if a in V['_amb']}   # where the part is at home
    far = {t for k in V['view']['pull'] for pid in A['_by_kind'].get(k, ()) for t in A['parts'][pid]['obj']}
    V['_view'] = {k: far | {t for r in V['kinds'][k] for t in V['recipes'][r]['style'] + V['recipes'][r]['about']} for k in V['view']['kinds']}
    return A, V


_AV = None


def backdrop(world_key, place_id, kind=None, place_words=(), world_words=(), faction_id=None, faction_words=(), t=0):
    """The public API. Returns a lib.Canvas (rows of RGB tuples) for loop frame t."""
    global _AV
    _AV = _AV or load()
    from lib import Canvas
    c = Canvas(BW, BH)
    c.px = render(_AV[0], plan(*_AV, world_key, place_id, kind, place_words, world_words, faction_id, faction_words), t % FRAMES)
    return c


# ============================================================ bake (offline only)
KEYS = {(255, 0, 254): 'K1', (0, 255, 254): 'K2', (128, 0, 127): 'K3'}


def _solid(col):
    from lib import Canvas
    c = Canvas(BW, BH)
    c.px = [[col] * BW for _ in range(BH)]
    return c


def _keep(kind, x, y, solid):
    """Slot-shape clip, so no drawing slip can put a solid pixel in the cast band (x 72..315, y >= 152)."""
    if kind in ('sky', 'cloud', 'far', 'seadeco', 'mid', 'mid2', 'boat', 'vehicle', 'wall', 'big', 'tall', 'high', 'low', 'banner', 'emblem',
                'wlight') or kind.startswith('bay'):
        return y <= 151
    if kind in ('side', 'flag'):
        return x <= 71 or not solid
    if kind == 'frame':
        return y <= 151 or x <= 71 or x >= 312 or not solid
    return True


def _lz(data: bytes) -> bytes:
    """Greedy LZ77 for _unlz (hash chains on 3-byte keys, 16-bit offsets, matches 3..130)."""
    out, lit, i, n, table = bytearray(), bytearray(), 0, len(data), {}

    def flush():
        for k in range(0, len(lit), 128):
            ch = lit[k:k + 128]
            out.append(len(ch) - 1)
            out.extend(ch)
        lit.clear()
    while i < n:
        best, boff = 0, 0
        key = data[i:i + 3]
        if len(key) == 3:
            for j in reversed(table.get(key, ())[-24:]):
                if i - j > 65535:
                    break
                m = 3
                while m < 130 and i + m < n and data[j + m] == data[i + m]:
                    m += 1
                if m > best:
                    best, boff = m, i - j
                    if m == 130:
                        break
        if best >= 4:
            flush()
            out.append(128 | (best - 3)); out.append(boff & 255); out.append(boff >> 8)
            for k in range(i, i + best):
                table.setdefault(data[k:k + 3], []).append(k)
            i += best
        else:
            table.setdefault(key, []).append(i)
            lit.append(data[i])
            i += 1
    flush()
    return bytes(out)


def _keyish(c):
    """A shaded faction key colour (hi(K1), dk(K1) ...) -> the key it came from, else None."""
    r, g, b = c
    if r > g + 70 and b > g + 70:
        return 'K1' if r >= 200 else 'K3'
    if g > r + 70 and b > r + 70 and g >= 150:
        return 'K2'
    return None


def bake_part(fn, a, k, kind='', faction=False):
    import room_kit as RK
    """Draw the part over black and over white; the difference is its alpha (exact for every linear blend:
    glow, tint, beam, vignette, smoke). -> cropped, palette-indexed frames (1, 2 or 4), LZ-packed, base64."""
    frames = []
    for t in range(FRAMES):
        b, w = _solid((0, 0, 0)), _solid((255, 255, 255))
        fn(RK.Hi(b), t, *a, **k); fn(RK.Hi(w), t, *a, **k)
        RK.refine(b, w, kind)
        fr = {}
        for y in range(BH):
            rb, rw = b.px[y], w.px[y]
            for x in range(BW):
                pb, pw = rb[x], rw[x]
                if pb == pw and pb in KEYS:
                    if _keep(kind, x, y, True):
                        fr[(x, y)] = KEYS[pb]
                    continue
                al = 255 - round(sum(pw[i] - pb[i] for i in range(3)) / 3)
                if al <= 2 or not _keep(kind, x, y, al > 200):
                    continue
                al = 255 if al >= 250 else max(8, al // 8 * 8)      # coarse alpha keeps palettes small
                col = tuple(min(255, round(pb[i] * 255 / al)) for i in range(3))
                if faction and _keyish(col):                        # faction parts: no stray magenta / cyan
                    fr[(x, y)] = _keyish(col) if al == 255 else (255, 200, 120, al)
                    continue
                fr[(x, y)] = col + (al,)
        frames.append(fr)
    if all(f == frames[0] for f in frames):
        frames = frames[:1]
    elif frames[0] == frames[2] and frames[1] == frames[3]:
        frames = frames[:2]
    keys = [p for f in frames for p in f]
    if not keys:
        return None
    x0, x1 = min(p[0] for p in keys), max(p[0] for p in keys)
    y0, y1 = min(p[1] for p in keys), max(p[1] for p in keys)
    shift = 0
    while True:                                       # > 254 colours: drop low colour bits
        q = lambda v: v if isinstance(v, str) else tuple(c >> shift << shift for c in v[:3]) + (v[3],)
        cols = sorted({q(v) for f in frames for v in f.values()}, key=str)
        if len(cols) <= 254:
            break
        shift += 1
    idx = {v: i + 1 for i, v in enumerate(cols)}
    raw = bytes(idx[q(f[(x, y)])] if (x, y) in f else 0 for f in frames for y in range(y0, y1 + 1) for x in range(x0, x1 + 1))
    return {'x': x0, 'y': y0, 'w': x1 - x0 + 1, 'h': y1 - y0 + 1, 'n': len(frames),
            'pal': [''] + [v if isinstance(v, str) else '%02x%02x%02x%02x' % v for v in cols],
            'd': base64.b64encode(_lz(raw)).decode()}


def bake():
    """room_kit*.py + room_types.py -> rooms/atlas.json (parts) + rooms/vocab.json (every table the runtime reads)."""
    import room_types as RT
    V = RT.vocab_doc()
    A = {'format': 'pixel-rooms/2', 'width': BW, 'height': BH, 'floor_y': FLOOR_Y, 'frames': FRAMES, 'parts': {}}
    for pid in sorted(RT.KIT):
        p = RT.KIT[pid]
        b = bake_part(p['fn'], p['a'], p['k'], p['kind'], 'faction' in p['tags'])
        assert b, ('empty part', pid)
        tg, obj = RT.part_tags(pid, p)
        A['parts'][pid] = dict(b, cat=p['cat'], kind=p['kind'], tags=tg, obj=obj)
    os.makedirs(os.path.dirname(ATLAS_PATH), exist_ok=True)
    for path, doc in ((ATLAS_PATH, A), (VOCAB_PATH, V)):
        with open(path, 'w', newline='\n') as fh:
            json.dump(doc, fh, separators=(',', ':'))
        print('wrote', path, os.path.getsize(path) // 1024, 'KB')


# ============================================================ proof: sheets, census, vectors, checks
def _canvas(px):
    from lib import Canvas
    c = Canvas(BW, BH)
    c.px = [list(r) for r in px]
    return c


def _img(px, s=4):
    from PIL import Image
    im = Image.new('RGB', (BW, len(px)))
    im.putdata([p for row in px for p in row])
    return im.resize((BW * s, len(px) * s), Image.NEAREST)


def _sheet(cells, cols, path, s=3, sub=True):
    """cells = [(label, sublabel, px rows)]"""
    from PIL import Image, ImageDraw
    W, H = BW * s, len(cells[0][2]) * s
    lh = 26 if sub else 14
    im = Image.new('RGB', (cols * (W + 8) + 8, -(-len(cells) // cols) * (H + lh + 8) + 8), (14, 12, 20))
    d = ImageDraw.Draw(im)
    for i, (label, sublabel, px) in enumerate(cells):
        x, y = 8 + (i % cols) * (W + 8), 8 + (i // cols) * (H + lh + 8)
        d.text((x, y), label[:W // 6], fill=(230, 220, 255))
        if sub:
            d.text((x, y + 12), sublabel[:W // 6], fill=(150, 140, 180))
        im.paste(_img(px, s), (x, y + lh))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path)
    print('wrote', path)


def read_save(game_dir):
    """READ-ONLY. GAZETTEER.md table rows -> [(id, kind hint, words)], FACTIONS.md seat column -> {place id: (faction id, words)}."""
    places, seats = [], {}
    for line in open(f'{game_dir}/GAZETTEER.md', encoding='utf-8').read().splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) >= 3 and re.match(r'^[a-z]+:[\w-]+$', cells[0]):
            pre = cells[0].split(':')[0]
            body = [c for c in cells[1:-1] if not re.match(r'^[a-z]+:[\w-]+$', c)]          # drop the parent-country cell
            places.append((cells[0], pre if pre in ('country', 'city') else None, re.sub(r'\[T\d+\]', '', ' . '.join(body))))
    for line in open(f'{game_dir}/FACTIONS.md', encoding='utf-8').read().splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) >= 6 and re.match(r'^[a-z]+:[\w-]+$', cells[0]) and re.match(r'^[a-z]+:[\w-]+$', cells[4]):
            seats.setdefault(cells[4], (cells[0], f'{cells[1]} {cells[5]}'))               # the first faction seated there
    return places, seats


def save_world(game_dir):
    """READ-ONLY. The world words the app has for an old save: CAMPAIGN.md setting + genre (looks.py's prose fallback)."""
    txt = open(f'{game_dir}/CAMPAIGN.md', encoding='utf-8').read()
    return ' '.join(m.group(1) for k in ('setting', 'genre') for m in re.finditer(rf'^\| {k} \| (.*?) \|$', txt, re.M))


SAVE = 'D:/TUI_Based/Test_Games/Test_3_Game/games/the-hundredth-wish'
# what that save's genre line boils down to: a bare "fantasy" beside modern words (the ambience test)
MIXED = 'Modern-world reincarnation; tower progression fantasy. Trams, clans, guilds, businesses'
SAVE_LOOK = 'modern city, electric trams, canals, harbor fog, guild billboards, phones, corporate towers'
WORLDS = {
    'jade': ('Jade sect world: misty karst peaks, lacquered halls, paper lanterns, bamboo, cultivators', [
        ('azure-cloud-hall', 'hall', 'Azure Cloud Sect main hall, jade pillars, master seats, incense', 'Azure Cloud Sect', 'azure cloud sect, white crane'),
        ('outer-court', 'courtyard', 'Outer disciples training courtyard with stone lions and weapon racks', 'Azure Cloud Sect', 'azure cloud sect, white crane'),
        ('thousand-step-gate', 'gate', 'Mountain gate at the foot of the thousand steps, red paifang', 'Azure Cloud Sect', 'azure cloud sect'),
        ('scripture-pavilion', 'library', 'Scripture pavilion, scroll shelves and a jade reading table', None, ''),
        ('pill-hall', None, 'Pill hall of the alchemy elders: cauldron, medicine cabinets, herbs drying', None, ''),
        ('drunken-crane', 'tavern', 'The Drunken Crane teahouse, wine jars, low tables, a storyteller screen', None, ''),
        ('lotus-market', 'market', 'Night market street of Lotus Town, paper lanterns and food stalls', None, ''),
        ('bamboo-sea', 'forest', 'The Bamboo Sea, green stalks in mist', None, ''),
        ('crimson-blade-hall', 'throne', 'Crimson Blade Hall, the patriarch sits on a black throne under red banners', 'Crimson Blade Sect', 'crimson blade sect, red and black, sword'),
        ('cloud-cliff-temple', 'temple', 'Cliffside monastery above the clouds, pagoda and stone stairs', None, ''),
        ('ghost-cavern', 'cave', 'Ghost Cavern, dripping rock, pale crystals, old bones', None, ''),
        ('willow-ferry', None, 'Willow ferry crossing on the lake at dusk, junk boats, lanterns', None, '')]),
    'neon': ('Neon megacity: rain, holograms, chrome megacorp towers, smog, night', [
        ('helix-lobby', 'hall', 'Helix Dynamics tower lobby, glass, reception desk, security scanners', 'Helix Dynamics', 'helix dynamics megacorp, cyan and white'),
        ('rainline-44', 'alley', 'Rainline 44, a back alley of dumpsters, cables and noodle steam', None, ''),
        ('sector-9', 'street', 'Sector 9 main strip, billboards, hover traffic, vending machines', None, ''),
        ('chrome-lotus', 'tavern', 'The Chrome Lotus bar, neon counter, booths, jukebox haze', 'Chrome Lotus Gang', 'chrome lotus gang, pink and black, lotus'),
        ('doc-vex', 'clinic', "Doc Vex's ripperdoc clinic, operating table, cryo tubes, monitors", None, ''),
        ('data-vault', None, 'Server vault B3, racks of blinking mainframes, red alarm light', 'Helix Dynamics', 'helix dynamics megacorp, cyan and white'),
        ('skyport', 'rooftop', 'Skyport landing pad on the roof, antennas, night skyline, rain', None, ''),
        ('undercity-drain', 'sewer', 'Undercity storm drain, toxic outflow, pipes, sparks', None, ''),
        ('pulse', 'club', 'Pulse nightclub, dance floor, DJ booth, spotlights', None, ''),
        ('bay-12', 'warehouse', 'Freight bay 12, containers, crates, a generator', None, ''),
        ('precinct-7', 'office', 'Precinct 7 police station, desks, cells, flickering panels', None, ''),
        ('coffin-flat', 'apartment', 'Coffin flat 2204, bunk bed, fridge, tv, window on the neon skyline', None, '')]),
    'frost': ('Frost fjords: snow, longships, timber halls, runestones, pine forests, northern sea', [
        ('jarls-hall', 'hall', "The Jarl's mead hall, long table, hearth fire, antlers and shields on timber walls", 'Wolf Clan', 'wolf clan, grey and red, claw'),
        ('high-seat', 'throne', 'The high seat of the Wolf Clan, a wooden throne, torches, weapon wall', 'Wolf Clan', 'wolf clan, grey and red, claw'),
        ('skerry-harbor', 'dock', 'Skerry harbor, longships at the pier, fish racks, gulls, cold sea', None, ''),
        ('ravens-rest', 'tavern', "Raven's Rest alehouse, kegs, benches, a stove, smoke", None, ''),
        ('ironwood', 'forest', 'Ironwood, dark pine forest under snowfall', None, ''),
        ('frostfang-pass', 'mountain', 'Frostfang pass, snow peaks, cliffs, blizzard wind', None, ''),
        ('hollow-ice', 'cave', 'The Hollow, an ice cave of blue stalagmites', None, ''),
        ('thorsby', 'village', 'Thorsby, snow-covered village of timber huts, smoke from the roofs', None, ''),
        ('rune-smithy', 'smithy', "Sigrun's forge, anvil, tool wall, embers", None, ''),
        ('barrow', 'tomb', 'The old barrow, stone sarcophagus, bones, cobwebs', None, ''),
        ('gods-stones', 'shrine', 'Ring of runestones on a snowy hill, offerings, a stone idol', None, ''),
        ('sea-wolf', 'ship', 'Deck of the longship Sea Wolf, grey sea, sail, ropes', 'Wolf Clan', 'wolf clan, grey and red, claw')]),
}


def _cell(A, V, label, *a, t=0):
    pl = plan(A, V, *a)
    return (label, f"{pl['kind']} > {pl['recipe']}" + (f"  [{a[5].split(':')[-1]}]" if len(a) > 5 and a[5] else ''), render(A, pl, t)), pl


def save_sheet(A, V, game_dir=SAVE, verbose=True):
    places, seats = read_save(game_dir)
    world, look = os.path.basename(game_dir.rstrip('/')), save_world(game_dir)
    if verbose:
        print('world tags', tags(V, look, world=True), '(without the ambience step:', tags(V, look), ')')
    cells = []
    for pid, kind, text in places:
        fac = seats.get(pid)
        cell, pl = _cell(A, V, pid, world, pid, kind, text, look, fac and fac[0], fac[1] if fac else '')
        cells.append(cell)
        if verbose:
            print(f"{pid:26s} {pl['kind']:10s} > {pl['recipe']:16s} tags {' '.join(pl['tags'])[:90]}" + (f'   <{fac[0]}>' if fac else ''))
    _sheet(cells, 5, f'{ROOT}/previews/rooms/hundredth_wish_places.png')
    return cells


def _halfblock(px, cast=True):
    """What the terminal shows (game-ui-v2 §4.y): the band = art rows 96..191, cast in front (native px)."""
    rows = [list(r) for r in px[96:192]]
    if cast:
        for n, cx in enumerate((100, 160, 220, 280)):
            col = (220, 190, 120) if not n else (40, 30, 60)
            for y in range(FLOOR_Y - 60, FLOOR_Y + 1):
                for x in range(cx - 12, cx + 13):
                    yy = y - (FLOOR_Y - 60)
                    if (yy < 20 and abs(x - cx) <= 8) or (20 <= yy < 44) or (yy >= 44 and abs(x - cx) > 2):
                        rows[y - 96][x] = col
    return rows


def proof():
    A, V = load()
    out = f'{ROOT}/previews/rooms'
    cells = save_sheet(A, V)
    world_cells = {}
    for wk, (look, places) in WORLDS.items():
        cs = [_cell(A, V, pid, wk, pid, kind, text, look, fac, fw)[0] for pid, kind, text, fac, fw in places]
        world_cells[wk] = cs
        _sheet(cs, 4, f'{out}/world_{wk}.png')
    # loops: 3 places x 4 frames
    strip = []
    for label, a in (('west-docks', ('the-hundredth-wish', 'loc:west-docks', None, 'West Docks Warehouses, night freight, union canteen', SAVE_LOOK)),
                     ('ravens-rest', ('frost', 'ravens-rest', 'tavern', "Raven's Rest alehouse, kegs, benches, a stove, smoke", WORLDS['frost'][0])),
                     ('rainline-44', ('neon', 'rainline-44', 'alley', 'Rainline 44, a back alley of dumpsters, cables and noodle steam', WORLDS['neon'][0]))):
        pl = plan(A, V, *a)
        fr = [render(A, pl, t) for t in range(FRAMES)]
        assert len({json.dumps(f) for f in fr}) > 1, (label, 'does not animate')
        strip += [(f'{label}  frame {t}', pl['recipe'], f) for t, f in enumerate(fr)]
    _sheet(strip, 4, f'{out}/loops.png')
    # terminal: half-block band with the cast slots
    term = [(lab, sub, _halfblock(px)) for lab, sub, px in cells[12:24] + world_cells['jade'][:4] + world_cells['neon'][:4] + world_cells['frost'][:4]]
    _sheet(term, 4, f'{out}/terminal_halfblock.png', s=2)
    # the old 24 ids as kinds, no words
    import stage as STG
    _sheet([_cell(A, V, sid, 'stage', sid, sid)[0] for sid in STG.STAGES], 6, f'{out}/stage_ids_as_kinds.png', s=2)
    # one place, four owners
    fc = []
    for pid, kind, text in (('great-hall', 'hall', 'Great hall with long table'), ('gatehouse', 'gate', 'City gate'), ('guild-office', 'office', 'Guild office desks')):
        for fac, fw in ((None, ''), ('Azure Cloud Sect', 'azure cloud'), ('Crimson Blade', 'crimson blade, black, sword'), ('Iron Wolves', 'iron wolves, claw'), ('Sun Bank', 'gold sun bank')):
            fc.append(_cell(A, V, f'{pid} / {fac or "(unowned)"}', 'w', pid, kind, text, 'stone kingdom' if kind != 'office' else 'modern city', fac, fw)[0])
    _sheet(fc, 5, f'{out}/factions.png')


def census(n=200, thr=.10, tol=24, verbose=True):
    """Near-duplicate census per recipe (= what a kind with no words becomes), n seeds, frame 0, no words.
    Two rooms are near-duplicates when fewer than `thr` of the pixels differ by more than `tol` on any channel."""
    import numpy as np
    A, V = load()
    none = (set(), set(), set(), set())
    out = {}
    for rid in V['recipes']:
        kept = []
        for i in range(n):
            sd = fnv1a32(f'census|{rid} place {i}'.encode())
            parts = [[nm] + o for nm, o in picks(A, V, rid, sd, none) if o]
            a = np.array(render(A, {'colours': livery.colours(sd), 'parts': parts}), dtype=np.int16)
            if all((np.abs(a - b).max(axis=2) > tol).mean() >= thr for b in kept):
                kept.append(a)
        out[rid] = len(kept)
        if verbose:
            print(f'{rid:20s} {len(kept):3d} / {n} distinct', flush=True)
    kinds = {k: sum(out[r] for r in g) if k in V['kind_spread'] else out[g[0]] for k, g in V['kinds'].items()}
    if verbose:
        print(f'TOTAL {sum(out.values())} distinct of {n * len(out)} sampled over {len(out)} recipes; min {min(out.values())} ({min(out, key=out.get)})')
    json.dump({'n': n, 'near_dup': f'<{thr:.0%} px differ by >{tol}', 'recipes': out, 'kinds': kinds, 'total': sum(out.values())},
              open(f'{ROOT}/rooms/census.json', 'w', newline='\n'), indent=1)
    return out


def _vector_cases():
    cases = [dict(world_key='the-hundredth-wish', place_id=pid, kind=kind, place_words=text, world_words=SAVE_LOOK, faction_id=None, faction_words='')
             for pid, kind, text in read_save(SAVE)[0][:0]]
    cases += [dict(world_key='w', place_id='The Gilded Stag', kind='tavern', place_words='', world_words='', faction_id=None, faction_words=''),
              dict(world_key='w', place_id='p1', kind=None, place_words='Café Zoë — brick walls, bookshelves', world_words='', faction_id=None, faction_words=''),
              dict(world_key='w', place_id='p2', kind='watchtower', place_words='', world_words='', faction_id='Iron Wolves', faction_words='iron wolves, claw'),
              dict(world_key='w', place_id='p3', kind=None, place_words='', world_words='', faction_id=None, faction_words=''),
              dict(world_key='the-hundredth-wish', place_id='loc:marigold', kind=None, place_words='Marigold clinic . Ordinary injuries and specialist mana treatment; triage, appointment queues, tired staff',
                   world_words=SAVE_LOOK, faction_id=None, faction_words=''),
              dict(world_key='the-hundredth-wish', place_id='loc:afterlight-hall', kind=None, place_words='Afterlight Guild Hall . Training rooms, kitchens, rescue equipment, paid contracts',
                   world_words=SAVE_LOOK, faction_id='guild:afterlight', faction_words='Afterlight Rescue-led clears and paid training')]
    for wk, (look, places) in WORLDS.items():
        cases += [dict(world_key=wk, place_id=pid, kind=kind, place_words=text, world_words=look, faction_id=fac, faction_words=fw)
                  for pid, kind, text, fac, fw in places[:4]]
    c = lambda pid, kind, text, world='', fac=None, fw='': dict(world_key='w', place_id=pid, kind=kind, place_words=text, world_words=world,
                                                                faction_id=fac, faction_words=fw)
    cases += [c('p-phrase', None, 'Coffin flat 2204 near the train station: bunk bed, fire stairs'),                     # phrases
              c('p-teahouse', None, 'The old tea house by the ice canals'),
              c('p-neg', 'tavern', 'A tavern with kegs and a long table, no fireplace, without windows'),                # negation
              c('p-neg2', 'cave', 'A dry cave: no bones, not a web in sight, crystals'),
              c('p-amb', 'hall', 'Guild hall, training rooms', MIXED),                                                   # ambience
              c('p-amb2', 'hall', 'Guild hall, training rooms', 'tower progression fantasy'),
              c('p-amb3', 'tavern', '', MIXED),
              c('country:brann', None, 'Brann Federation; northern industrial cities . Winter railways, public baths, machine shops, '
                                       'amateur fight leagues.', MIXED),                                               # calm views
              c('city:vesper', None, 'Alpine industrial capital; foundries, ice canals, old tower expeditions.', MIXED),
              c('city:larkspur', None, 'Home city. Electric trams beside canal warehouses; fog from the harbor, cheap breakfast stalls, '
                                       'bright guild billboards.', MIXED, 'civic:larkspur', 'Larkspur City Council; local government'),
              c('p-council', 'office', 'Council chamber', MIXED, 'civic:larkspur', 'Larkspur City Council; local government'),
              c('p-claw', 'office', 'Guild office', MIXED, 'guild:claw', 'Iron Claw mercenaries')]
    return cases


def vectors(write=True):
    A, V = load()
    out = []
    for c in _vector_cases():
        pl = plan(A, V, **c)
        px = render(A, pl, 0)
        out.append({'in': c, 'tags': pl['tags'], 'no': pl['no'], 'view': pl['view'], 'world_tags': pl['world_tags'], 'kind': pl['kind'],
                    'recipe': pl['recipe'], 'seed': pl['seed'],
                    'faction_seed': pl['faction_seed'], 'colours': pl['colours'], 'parts': pl['parts'],
                    'sha256': hashlib.sha256(bytes(v for row in px for p in row for v in p)).hexdigest()})
    lines = ('Café Zoë — brick walls, bookshelves', 'Torches & BARRELS; the kegs', 'crates boxes glasses',
             'Coffin flat near the train station, fire stairs', 'kegs, no fireplace; without any windows', MIXED)
    doc = {'format': 'pixel-rooms-vectors/2', 'note': 'sha256 of frame 0 as 384*192*3 RGB bytes, row-major', 'tokenizer': [
        {'text': t, 'tags': tags(V, t), 'no': read(V, t)[1], 'as_world': tags(V, t, world=True)} for t in lines], 'cases': out}
    if write:
        with open(VEC_PATH, 'w', newline='\n') as fh:
            json.dump(doc, fh, indent=1)
        print('wrote', VEC_PATH, len(out), 'cases')
    return doc


def counts():
    A, V = load()
    cats = {}
    for p in A['parts'].values():
        cats[p['cat']] = cats.get(p['cat'], 0) + 1
    generic = [k for k in V['kinds'] if k not in V['recipes'] or len(V['kinds'][k]) > 1]
    print('PARTS', len(A['parts']), '|', ', '.join(f'{k} {v}' for k, v in sorted(cats.items(), key=lambda kv: -kv[1])))
    print('KINDS', len(V['kinds']), f'({len(generic)} generic, {len(V["kinds"]) - len(generic)} single-recipe) | kind words', len(V['kind_syn']),
          '| RECIPES', len(V['recipes']), '| TAGS', len(V['tags']), '| SYN', len(V['syn']), '| STOP', len(V['stop']))
    print('atlas', os.path.getsize(ATLAS_PATH) // 1024, 'KB | vocab', os.path.getsize(VOCAB_PATH) // 1024, 'KB')


def catalogue():
    """Every kit part alone on a neutral ground, one sheet per category."""
    A, V = load()
    kc = [(176, 42, 52), (232, 192, 64), (110, 26, 32)]
    for cat in sorted({p['cat'] for p in A['parts'].values()}):
        cells = []
        for pid, p in A['parts'].items():
            if p['cat'] != cat:
                continue
            px = [[(58, 58, 70) if (x // 16 + y // 16) % 2 else (52, 52, 64) for x in range(BW)] for y in range(BH)]
            _blit(px, _decode(A, pid), 0, 0, 0, 0, kc)
            cells.append((pid, ' '.join(p['obj']) + ' | ' + ' '.join(t for t in p['tags'] if t not in p['obj']), px))
        _sheet(cells, 8, f'{ROOT}/previews/rooms/kit_{cat}.png', s=2)


def check():
    """The one runnable check: hashes, tokenizer, LZ round trip, determinism, cast band clear, every part tagged,
    old 24 ids resolve, faction colours shared, loops, test vectors reproduce."""
    import stage as STG
    assert fnv1a32(b'') == 0x811C9DC5 and fnv1a32(b'a') == 0xE40C292C and fmix32(1) == 0x514E28B7
    blob = bytes([1, 2, 3, 1, 2, 3, 1, 2, 3, 9] * 40 + list(range(200)))
    assert _unlz(_lz(blob)) == blob and _unlz(_lz(b'')) == b''
    A, V = load()
    assert words('Café Zoë — the BRICK-walls of 2 inns') == ['cafe', 'zoe', 'brick', 'walls', 'inns'] == WR.tokenize('Café Zoë — the BRICK-walls of 2 inns')
    assert tags(V, 'the bricks, Torches and boxes') == ['brick', 'torch']
    # ---- phrases, negation, ambience, calm views (wordread + the tables in vocab.json)
    assert read(V, 'kegs, no fireplace; without any windows, kegs') == (['kegs', 'kegs'], ['fireplace', 'window'])
    assert 'coffin' not in tags(V, 'Coffin flat 2204') and resolve_kind(V, None, 'p', 'Coffin flat 2204 near the train station') == 'apartment'
    assert resolve_kind(V, None, 'p', 'the old tea house') == 'teahouse' and resolve_kind(V, None, 'loc:train-station', '') == 'station'
    assert 'fantasy' in tags(V, MIXED) and 'fantasy' not in tags(V, MIXED, world=True) and tags(V, 'epic fantasy', world=True) == ['fantasy']
    assert plan(A, V, 'w', 'x', 'tavern', '', MIXED)['recipe'] == 'diner' and plan(A, V, 'w', 'x', 'tavern', '', 'epic fantasy')['recipe'] == 'tavern'
    for i in range(40):
        pl = plan(A, V, 'w', f'x{i}', 'tavern', 'kegs and a long table, no fireplace, windowless')
        assert not any('fireplace' in A['parts'][p[1]]['obj'] or 'window' in A['parts'][p[1]]['obj'] for p in pl['parts']), pl['parts']
        pl = plan(A, V, 'w', f'country:c{i}', None, 'Northern industrial cities. Winter railways, public baths, machine shops, fight leagues, snowmen, trains', MIXED)
        assert pl['view'] and len(pl['tags']) <= V['view']['max'] and all(p[0] in V['view']['slots'] for p in pl['parts']), pl
        assert not any(A['parts'][p[1]]['kind'] in ('mid', 'vehicle') and 'train' in A['parts'][p[1]]['tags'] for p in pl['parts']), pl['parts']
        pl = plan(A, V, 'w', f'p{i}', 'office', 'Council chamber', MIXED, f'civic:{i}', 'City Council; local government')
        assert all(p[1] in V['emblem_plain'] for p in pl['parts'] if p[0] == 'emblem'), pl['parts']
        pl = plan(A, V, 'w', f'h{i}', 'hall', 'Guild hall, mercenary security', MIXED)                 # no armour stands beside trams
        assert not any('armor' in A['parts'][p[1]]['tags'] or 'torch' in A['parts'][p[1]]['tags'] for p in pl['parts']), pl['parts']
    assert any('armor' in A['parts'][p[1]]['obj'] for p in plan(A, V, 'w', 'h', 'hall', 'Guild hall with a suit of armor', MIXED)['parts'])
    assert any(p[1] == 'emblem.claw' for p in plan(A, V, 'w', 'p', 'office', 'Guild office', MIXED, 'guild:claw', 'Iron Claw mercenaries')['parts'])
    assert resolve_kind(V, None, 'loc:marigold', 'Marigold clinic yard') == 'clinic' and resolve_kind(V, None, 'x', 'The big yard') == 'workshop'
    assert resolve_kind(V, 'Throne Room', 'x', '') == 'throne_room' and resolve_kind(V, None, 'x', 'zzz') == V['kind_default']
    assert resolve_kind(V, None, 'city:larkspur', 'warehouses') == 'city' and resolve_kind(V, None, 'loc:harbor-hospital', '') == 'hospital'
    for pid, p in A['parts'].items():
        assert p['tags'] and all(t in V['_tags'] for t in p['tags']), pid
    for sid in STG.STAGES:
        assert V['kinds'][sid][0] == sid, sid
    none = (set(), set(), set(), set())
    for rid, rec in V['recipes'].items():
        for i in range(6):
            sd = fnv1a32(f'w|{rid}{i}'.encode())
            pl = {'colours': livery.colours(sd), 'parts': [[n] + o for n, o in picks(A, V, rid, sd, none) if o]}
            assert render(A, pl, i % 4) == render(A, pl, i % 4 + 4), rid
    # cast band x72..315, y>=152: only floor / rug / fx / light overlays may be solid there, whatever slot a part lands in
    ok_kinds = ('floor', 'rug', 'fx', 'beam', 'grade', 'vig', 'hang')
    for pid, p in A['parts'].items():
        if p['kind'] in ok_kinds:
            continue
        x0, y0, w, h, pal, frames = _decode(A, pid)
        for fr in frames:
            for j in range(h):
                for i in range(w):
                    e = pal[fr[j * w + i]]
                    if e is not None and (isinstance(e, int) or e[3] > 200) and y0 + j >= 152:
                        for x in (x0 + i, BW - 1 - (x0 + i)):
                            assert not 76 <= x <= 311, (pid, x, y0 + j)
    a = plan(A, V, 'wuxia', 'Azure Hall', 'hall', 'sect hall', '', 'Azure Sect')
    b = plan(A, V, 'wuxia', 'Azure Gate', 'gate', 'mountain gate', '', 'Azure Sect')
    assert a['colours'] == b['colours'] and a['seed'] != b['seed'] and a['faction_seed'] == livery.faction_seed('wuxia', 'Azure Sect')
    assert [p for p in a['parts'] if p[0] in ('banner', 'emblem')] and plan(A, V, 'wuxia', 'Azure Hall', 'hall', 'sect hall') == plan(A, V, 'wuxia', 'Azure Hall', 'hall', 'sect hall')
    assert plan(A, V, 'w', 'x', 'tavern', 'a fireplace and kegs')['recipe'] == 'tavern'
    assert any(p[1].startswith('big.fireplace') for p in plan(A, V, 'w', 'x', 'tavern', 'a fireplace and kegs')['parts'])
    assert plan(A, V, 'w', 'x', 'alley', '', 'neon megacity')['recipe'] == 'cyber_alley' and plan(A, V, 'w', 'x', 'alley')['recipe'] == 'alley'
    WR.demo()
    if os.path.exists(VEC_PATH):
        assert json.load(open(VEC_PATH)) == json.loads(json.dumps(vectors(write=False))), 'test_vectors.json is stale'
    print('ok:', len(V['kinds']), 'kinds,', len(V['recipes']), 'recipes,', len(A['parts']), 'parts,', os.path.getsize(ATLAS_PATH) // 1024, 'KB atlas')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'counts'
    {'bake': bake, 'check': check, 'counts': counts, 'catalogue': catalogue, 'proof': proof, 'vectors': vectors,
     'census': lambda: census(*(int(a) for a in sys.argv[2:])), 'save': lambda: save_sheet(*load(), *sys.argv[2:])}[cmd]()
