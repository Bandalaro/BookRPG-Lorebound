"""Build everything: sprites/*.json, previews/*.png|gif."""
import json, os, random, sys
from PIL import Image, ImageDraw
import genres_a, genres_b, quits
from rig import Rig
from closeup import closeup
from specs import SPECS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENRES = [genres_a.action_fantasy, genres_a.romance, genres_a.wuxia, genres_a.regression, genres_a.horror,
          genres_b.cyber_world, genres_b.crime, genres_b.detective, genres_b.mafia, genres_b.mystery]
ORDER = ['new_game', 'load_game', 'settings', 'quit']


def order(g):
    """The animations to export: the 3 menu ones, then every quit variant (quit, quit_2, quit_3, ...)."""
    qs = sorted((k for k in g['anims'] if k == 'quit' or k.startswith('quit_')), key=lambda k: int(k[5:]) if k[5:].isdigit() else 1)
    return ORDER[:3] + qs
BG = (22, 19, 30)
SW = 128           # title sprite size (32 -> 64 -> 128; hand-redrawn each time)


def hx(c):
    return '#%02x%02x%02x' % c


def is_focus(f):
    """Close-up frames fill the sprite box edge to edge near the bottom."""
    return sum(p is not None for p in f['cv'].px[116]) >= 96


def _snap_if_needed(g):
    cols = set()
    for name in order(g):
        for f in g['anims'][name]:
            for row in f['cv'].px:
                cols.update(p for p in row if p is not None)
    step = 4
    while len(cols) > 254:      # pxb/1: index 255 = transparent
        step *= 2
        snap = lambda p: tuple(min(255, (v + step // 2) // step * step) for v in p)
        for name in order(g):
            for f in g['anims'][name]:
                f['cv'].px = [[snap(p) if p is not None else None for p in row] for row in f['cv'].px]
        cols = {p for name in order(g) for f in g['anims'][name] for row in f['cv'].px for p in row if p is not None}


def export_json(g):
    _snap_if_needed(g)
    pal, idx = [], {}
    anims = {}
    for name in order(g):
        frames = []
        for f in g['anims'][name]:
            rows = []
            for y in range(SW):
                row = ''
                for x in range(SW):
                    p = f['cv'].px[y][x]
                    if p is None:
                        row += '..'
                    else:
                        if p not in idx:
                            idx[p] = len(pal); pal.append(hx(p))
                        row += '%02x' % idx[p]
                rows.append(row)
            fr = {'ms': f['ms'], 'screen_fx': f['screen_fx'], 'rows': rows}
            if is_focus(f):
                fr['focus'] = True
            if f.get('say'):
                fr['say'] = f['say']
            frames.append(fr)
        anims[name] = {'loop': name == 'settings', 'frames': frames}
    assert len(pal) <= 254, (g['id'], len(pal))
    out = {k: g[k] for k in ('id', 'title', 'character', 'scene', 'sprite_desc', 'actions', 'dialogue')}
    out.update({'format': 'pixel-scene/1', 'width': SW, 'height': SW,
                'pixel_encoding': 'each row = %d pixels x 2 hex chars' % SW + '; ".." = transparent, otherwise index into palette',
                'palette': pal, 'animations': anims})
    os.makedirs(f'{ROOT}/sprites', exist_ok=True)
    with open(f'{ROOT}/sprites/{g["id"]}.json', 'w') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    return out


def render(cv, s=4, fxs=(), seed=0, bg=BG):
    im = Image.new('RGB', (SW, SW), bg)
    for y in range(SW):
        for x in range(SW):
            if cv.px[y][x]:
                im.putpixel((x, y), cv.px[y][x])
    fxs = set(fxs)
    if 'blackout' in fxs:
        base = Image.new('RGB', (SW, SW), (0, 0, 0))
        for y in range(SW):
            for x in range(SW):
                if cv.px[y][x]:
                    base.putpixel((x, y), cv.px[y][x])
        im = base
    if 'red_tint' in fxs:
        im = Image.blend(im, Image.new('RGB', (SW, SW), (150, 0, 20)), .28)
    if 'dim' in fxs or 'flicker' in fxs:
        im = Image.blend(im, Image.new('RGB', (SW, SW), (0, 0, 0)), .35)
    if 'invert' in fxs:
        im = Image.eval(im, lambda v: 255 - v)
    if 'flash' in fxs:
        im = Image.blend(im, Image.new('RGB', (SW, SW), (255, 255, 255)), .55)
    im = im.resize((SW * s, SW * s), Image.NEAREST)
    if 'shake' in fxs:
        r = random.Random(seed)
        im = im.transform(im.size, Image.AFFINE, (1, 0, r.choice((-s, s)), 0, 1, r.choice((-s // 2, s // 2))), fillcolor=bg)
    return im


def export_previews(g):
    os.makedirs(f'{ROOT}/previews', exist_ok=True)
    s = 3
    maxf = max(len(g['anims'][k]) for k in order(g))
    pad = 6; lab = 18
    sheet = Image.new('RGB', (110 + maxf * (SW * s + pad), len(order(g)) * (SW * s + pad + lab)), (14, 12, 20))
    d = ImageDraw.Draw(sheet)
    for r, name in enumerate(order(g)):
        y0 = r * (SW * s + pad + lab)
        d.text((6, y0 + 4), name.upper().replace('_', ' '), fill=(230, 220, 255))
        frames = g['anims'][name]
        for i, f in enumerate(frames):
            sheet.paste(render(f['cv'], s, f['screen_fx'], i), (110 + i * (SW * s + pad), y0 + lab))
        gif = []; durs = []
        for i, f in enumerate(frames):
            gif.append(render(f['cv'], 4, f['screen_fx'], i)); durs.append(f['ms'])
            if 'shake' in f['screen_fx'] and f['ms'] > 150:
                gif.append(render(f['cv'], 8, f['screen_fx'], i + 7)); durs[-1] = f['ms'] // 2; durs.append(f['ms'] // 2)
        gif[0].save(f'{ROOT}/previews/{g["id"]}_{name}.gif', save_all=True, append_images=gif[1:], duration=durs,
                    loop=0, disposal=2)
    sheet.save(f'{ROOT}/previews/{g["id"]}_sheet.png')


def export_cast(gs):
    s = 3
    im = Image.new('RGB', (10 * (SW * s + 8) + 8, 2 * (SW * s + 8) + 30), (14, 12, 20))
    d = ImageDraw.Draw(im)
    for i, g in enumerate(gs):
        x = 8 + i * (SW * s + 8)
        im.paste(render(g['anims']['settings'][0]['cv'], s), (x, 8))
        glows = {'action_fantasy': '#ff4020', 'romance': '#ff2a5a', 'wuxia': '#7af0e0', 'regression': '#ffd040', 'horror': '#ff2030',
                 'cyber_world': '#00f0ff', 'mystery': '#7affc8'}
        ex = {'romance': 'crazy', 'crime': 'angry', 'detective': 'angry'}.get(g['id'], 'menace')
        im.paste(render(closeup(Rig(SPECS[g['id']]), ex, glows.get(g['id'])), s), (x, 16 + SW * s))
        d.text((x, 2 * (SW * s + 8) + 12), g['title'], fill=(230, 220, 255))
    im.save(f'{ROOT}/previews/_cast.png')


STAGE_ONLY = sys.argv[1:] == ['stage']    # `python build.py stage` = only the Stage 4 location backdrops

if __name__ == '__main__' and not STAGE_ONLY:
    built = []
    for fn in GENRES:
        g = quits.extend(fn())
        j = export_json(g)
        export_previews(g)
        built.append(g)
        print(g['id'], 'palette', len(j['palette']), 'frames', {k: len(v['frames']) for k, v in j['animations'].items()})
    export_cast(built)


# ============================================================ backgrounds
import bg as BGM
from PIL import Image as _I


def bg_frames(gid):
    return [BGM.SCENES[gid](t) for t in range(BGM.FRAMES)]


def _ms_list(gid):
    m = BGM.FRAME_MS[gid]
    return m if isinstance(m, list) else [m] * BGM.FRAMES


def crack_layer(gid):
    from lib import Canvas
    import fx as FX
    c = Canvas(BGM.BW, BGM.BH)
    seed = sum(map(ord, gid))
    r = random.Random(seed)
    cx, cy = r.choice((r.randint(14, 24), r.randint(72, 82))) * 2, r.randint(10, 30) * 2   # old 96x48 spots, x2
    FX.crack(c, cx, cy, seed, branches=7, length=90, col=(220, 236, 255))
    FX.crack(c, r.randint(6, 20) * 2, r.randint(30, 42) * 2, seed + 1, branches=5, length=34, col=(220, 236, 255))
    FX.crack(c, r.randint(76, 90) * 2, r.randint(4, 14) * 2, seed + 2, branches=5, length=34, col=(220, 236, 255))
    return c


def crack_rows(gid):
    c = crack_layer(gid)
    cols = sorted({p for row in c.px for p in row if p is not None})
    rows = [''.join('..' if p is None else '%02x' % cols.index(p) for p in row) for row in c.px]
    return {'palette': ['#%02x%02x%02x' % p for p in cols], 'rows': rows}


def export_bg_json(gid, frames, ms=None, sub='', stage=False):
    # quantise all frames together to one <=255 colour palette
    strip = _I.new('RGB', (BGM.BW, BGM.BH * len(frames)))
    for i, f in enumerate(frames):
        for y in range(BGM.BH):
            for x in range(BGM.BW):
                strip.putpixel((x, y + i * BGM.BH), f.px[y][x])
    q = strip.quantize(colors=255, method=_I.Quantize.MEDIANCUT, dither=_I.Dither.NONE)
    pal = q.getpalette()[:255 * 3]
    pal_hex = ['#%02x%02x%02x' % tuple(pal[i:i + 3]) for i in range(0, len(pal), 3)]
    data = q.load()
    out_frames = []
    for i, ms in enumerate(ms or _ms_list(gid)):
        rows = [''.join('%02x' % data[x, y + i * BGM.BH] for x in range(BGM.BW)) for y in range(BGM.BH)]
        out_frames.append({'ms': ms, 'rows': rows})
    used = max(int(r[k:k + 2], 16) for f in out_frames for r in f['rows'] for k in range(0, len(r), 2))
    doc = {'format': 'pixel-bg/1', 'id': gid, 'width': BGM.BW, 'height': BGM.BH,
           'sprite_anchor': {'x': BGM.ANCHOR[0], 'y': BGM.ANCHOR[1]},
           'note': 'draw the %dx%d sprite' % (SW, SW) + ' with its top-left at sprite_anchor; frames loop forever',
           'palette': pal_hex[:used + 1], 'frames': out_frames,
           'crack_overlay': crack_rows(gid),
           'crack_note': 'draw on top (".." = see-through) once any sprite frame with screen_fx "crack" has played'}
    if stage:   # location backdrop: no crack overlay, several actors stand on floor_y
        del doc['crack_overlay'], doc['crack_note']
        doc['floor_y'] = STG.FLOOR_Y
        doc['note'] = ('Stage 4 location backdrop: sprite_anchor = hero sprite top-left (bg.py convention); every cast '
                       'sprite stands with its feet on floor_y; frames loop forever')
    os.makedirs(f'{ROOT}/backgrounds{sub}', exist_ok=True)
    with open(f'{ROOT}/backgrounds{sub}/{gid}.json', 'w', **({'newline': chr(10)} if stage else {})) as fh:
        json.dump(doc, fh, indent=1)
    # return the quantised frames so previews match what the TUI shows
    qf = []
    for i in range(len(frames)):
        rgb = q.convert('RGB').crop((0, i * BGM.BH, BGM.BW, (i + 1) * BGM.BH))
        qf.append(rgb)
    return qf


def composite(bg_img, f, s=6, seed=0, cracked=None):
    """bg_img: PIL BWxBH backdrop, f: sprite frame dict. Applies screen fx to whole scene."""
    im = bg_img.copy()
    fxs = set(f['screen_fx'])
    if is_focus(f):
        im = _I.blend(im, _I.new('RGB', im.size, (0, 0, 0)), .55)
    if 'blackout' in fxs:
        im = _I.new('RGB', im.size, (0, 0, 0))
    ax, ay = BGM.ANCHOR
    for y in range(SW):
        for x in range(SW):
            p = f['cv'].px[y][x]
            if p:
                im.putpixel((ax + x, ay + y), p)
    if cracked is not None:
        for y in range(BGM.BH):
            for x in range(BGM.BW):
                if cracked.px[y][x]:
                    im.putpixel((x, y), cracked.px[y][x])
    W, H = im.size
    if 'red_tint' in fxs:
        im = _I.blend(im, _I.new('RGB', im.size, (150, 0, 20)), .28)
    if 'dim' in fxs or 'flicker' in fxs:
        im = _I.blend(im, _I.new('RGB', im.size, (0, 0, 0)), .4)
    if 'invert' in fxs:
        im = _I.eval(im, lambda v: 255 - v)
    if 'flash' in fxs:
        im = _I.blend(im, _I.new('RGB', im.size, (255, 255, 255)), .55)
    if 'static' in fxs:
        r = random.Random(seed)
        for _ in range(W * H // 12):
            v = r.choice((60, 120, 190, 240)); im.putpixel((r.randrange(W), r.randrange(H)), (v, v, v))
    im = im.resize((W * s, H * s), _I.NEAREST)
    if 'shake' in fxs:
        r = random.Random(seed)
        im = im.transform(im.size, _I.AFFINE, (1, 0, r.choice((-s, s)), 0, 1, r.choice((-s, s))), fillcolor=(0, 0, 0))
    return im


def export_scene_previews(g, qbg):
    os.makedirs(f'{ROOT}/previews/scenes', exist_ok=True)
    bms = _ms_list(g['id'])
    for name in order(g):
        frames, durs = [], []
        tb, bi = 0, 0
        crk = None
        for i, f in enumerate(g['anims'][name]):
            if 'crack' in f['screen_fx']:
                crk = crack_layer(g['id'])
            # sample the background loop along the sprite timeline (step ~ every 120 ms)
            left = f['ms']
            while left > 0:
                step = min(left, 120)
                frames.append(composite(qbg[bi], f, 2, i * 10 + len(frames), crk)); durs.append(step)
                left -= step; tb += step
                if tb >= bms[bi]:
                    tb = 0; bi = (bi + 1) % len(qbg)
        frames[0].save(f'{ROOT}/previews/scenes/{g["id"]}_{name}.gif', save_all=True, append_images=frames[1:],
                       duration=durs, loop=0)


def export_bg_overview(all_q):
    s = 2
    bw, bh = BGM.BW, BGM.BH
    im = _I.new('RGB', (2 * (bw * s + 8) + 8, 5 * (bh * s + 8) + 8), (14, 12, 20))
    for i, (gid, (q, g)) in enumerate(all_q.items()):
        x = 8 + (i % 2) * (bw * s + 8); y = 8 + (i // 2) * (bh * s + 8)
        im.paste(composite(q[0], g['anims']['settings'][0], s), (x, y))
    im.save(f'{ROOT}/previews/_scenes.png')


def build_backgrounds(gs):
    all_q = {}
    for g in gs:
        q = export_bg_json(g['id'], bg_frames(g['id']))
        export_scene_previews(g, q)
        all_q[g['id']] = (q, g)
        print('bg', g['id'], 'ok')
    export_bg_overview(all_q)


if __name__ == '__main__' and not STAGE_ONLY:
    build_backgrounds(built)


# ============================================================ Stage 4 location backdrops
import stage as STG


def build_stages():
    """backgrounds/stage/<id>.json + previews/_stage.png (the ship step below copies + packs it into python/rpgtui/)."""
    s, cols = 3, 4
    W, H = BGM.BW * s, BGM.BH * s
    sheet = _I.new('RGB', (cols * (W + 8) + 8, -(-len(STG.STAGES) // cols) * (H + 22) + 8), (14, 12, 20))
    from PIL import ImageDraw as _D
    d = _D.Draw(sheet)
    for i, (sid, fn) in enumerate(STG.STAGES.items()):
        m = STG.STAGE_MS.get(sid, 260)
        q = export_bg_json(sid, [fn(t) for t in range(BGM.FRAMES)], m if isinstance(m, list) else [m] * BGM.FRAMES,
                           '/stage', stage=True)
        x, y = 8 + (i % cols) * (W + 8), 8 + (i // cols) * (H + 22)
        d.text((x, y), sid, fill=(230, 220, 255))
        sheet.paste(q[0].resize((W, H), _I.NEAREST), (x, y + 14))
        print('stage', sid, 'ok')
    os.makedirs(f'{ROOT}/previews', exist_ok=True)
    sheet.save(f'{ROOT}/previews/_stage.png')


if __name__ == '__main__':
    build_stages()
    import pack_art                     # copy the bake output into python/rpgtui as pxb/1 (Rust embeds it from there)
    pack_art.ship(('backgrounds/stage',) if STAGE_ONLY else tuple(pack_art.SHIP))
