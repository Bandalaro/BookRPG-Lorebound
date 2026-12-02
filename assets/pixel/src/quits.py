"""Extra quit animations: quits_<world>.py per world, merged into the genre by build.py.

A world module defines
    def build(R) -> [dict(frames=[F(...), ...], action='one-line description', lines=['spoken line', ...]), ...]
with R = Rig(SPECS[world]). Each becomes quit_2, quit_3, ... in order. REPLACE_QUIT = True drops the genre's own
"quit" and makes the first new one "quit" (romance: no yandere). The title picks one at random, never the same
twice in a row. Screen wipes are frame screen_fx "kind:N" (N = 0..100): see python/rpgtui/art/pixel_scene.py WIPES.
"""
import importlib
import os

from rig import Rig
from specs import SPECS

HERE = os.path.dirname(os.path.abspath(__file__))


def extend(g):
    wid = g['id']
    if not os.path.exists(os.path.join(HERE, f'quits_{wid}.py')):
        return g
    m = importlib.import_module(f'quits_{wid}')
    items = m.build(Rig(SPECS[wid]))
    if getattr(m, 'REPLACE_QUIT', False):
        for d in (g['anims'], g['actions'], g['dialogue']):
            d.pop('quit', None)
        keys = ['quit'] + [f'quit_{i}' for i in range(2, len(items) + 1)]
    else:
        keys = [f'quit_{i}' for i in range(2, len(items) + 2)]
    for k, it in zip(keys, items):
        assert it['frames'] and all('cv' in f for f in it['frames']), (wid, k)
        g['anims'][k] = it['frames']
        g['actions'][k] = it['action']
        g['dialogue'][k] = it['lines']
    return g
