"""Genres 1-5: action fantasy, romance, wuxia, regression, horror."""
from lib import Canvas, ramp, mix
from rig import Rig
from closeup import closeup
from specs import SPECS
import fx


def F(cv, ms=120, screen=None, say=None):
    d = {'cv': cv, 'ms': ms, 'screen_fx': screen or []}
    if say:
        d['say'] = say
    return d


def P(**kw):
    """Pose dict. Offsets (dx, dy, head_dy, cape_sway, hair_sway) are authored on the old 32-grid and scaled x4
    here to the rig's 128-space (HD art 2; was x2 to 64-space), so every animation keeps its old timing and
    composition. Fractions are fine (.5 = 2 px) for the finer in-between motion the 128 canvas allows.
    Item 'at' points and fx coordinates are NOT scaled: write them in 128-space."""
    for k in ('dx', 'dy', 'head_dy', 'cape_sway', 'hair_sway'):
        if k in kw:
            kw[k] = round(kw[k] * 4)
    return kw


# ---------------------------------------------------------------- palette budget
_LAST = {}          # world id -> the genre's anims (set by each genre function, read by finish())


def _cdist(p, q):
    """Perceptual-ish colour distance (weighted RGB, a bit of luma so merges keep values, not just hues)."""
    dr, dg, db = p[0] - q[0], p[1] - q[1], p[2] - q[2]
    rm = (p[0] + q[0]) / 2
    return (2 + rm / 256) * dr * dr + 4 * dg * dg + (2 + (255 - rm) / 256) * db * db


def fit(canvases, n=254):
    """One shared palette of <= n colours over all canvases (in place): the rarest colours merge into their
    nearest surviving neighbour, as bg.fit_palette does for the backgrounds. Deterministic."""
    import heapq
    from collections import Counter
    canvases = list({id(c): c for c in canvases}.values())
    cnt = Counter()
    for c in canvases:
        for row in c.px:
            cnt.update(p for p in row if p is not None)
    if len(cnt) <= n:
        return 0
    alive = dict(cnt); parent = {}
    heap = [(v, p) for p, v in alive.items()]; heapq.heapify(heap)
    while len(alive) > n:
        v, p = heapq.heappop(heap)
        if alive.get(p) != v:
            continue
        del alive[p]
        q = min(alive, key=lambda q: (_cdist(p, q), q))
        alive[q] += v; parent[p] = q
        heapq.heappush(heap, (alive[q], q))
    def root(p):
        while p in parent:
            p = parent[p]
        return p
    mp = {p: root(p) for p in parent}
    for c in canvases:
        c.px = [[mp.get(p, p) for p in row] for row in c.px]
    return len(mp)


def finish(wid, items, drop_quit=False):
    """Called by quits_<wid>.build at the end: fits the genre's frames + the extra quits into ONE palette of
    <= 254 colours (index 255 = transparent in pxb/1), so build.py never has to snap colours."""
    cvs = [f['cv'] for it in items for f in it['frames']]
    for k, fr in _LAST.get(wid, {}).items():
        if not (drop_quit and k == 'quit'):
            cvs += [f['cv'] for f in fr]
    fit(cvs)
    return items


# =============================================================== ACTION FANTASY
def action_fantasy():
    R = Rig(SPECS['action_fantasy'])
    back = dict(kind='greatsword', hand='L', at=(96, 52), angle=118, behind=True)   # hilt over the right shoulder
    held_hi = lambda ang=-95, glow=None: dict(kind='greatsword', hand='R', angle=ang, glow=glow)
    A = {}
    # NEW GAME: draws the greatsword, it ignites, he slams it down
    fr = []
    c = R.draw(P(items=[back])); fx.particles(c, 'ember', 7, 4, 0)
    fr.append(F(c, 500))
    fr.append(F(R.draw(P(items=[back], expr='smirk', arms=('down', 'up'))), 160))
    fr.append(F(R.draw(P(items=[held_hi(-80)], arms=('down', 'high'), expr='smirk', cape_sway=.5)), 140))
    c = R.draw(P(items=[held_hi(-90, '#ffb040')], arms=('high', 'high'), expr='angry', cape_sway=1))
    fx.sparkle(c, 86, 14, '#ffd070', True); fx.particles(c, 'ember', 3, 10, 1)
    fr.append(F(c, 260, say='By the Ashen Oath...'))
    c = R.draw(P(items=[held_hi(-90, '#ffb040')], arms=('high', 'high'), expr='angry', cape_sway=1.5), )
    fx.aura(c, '#ff8a2a', 6); fx.particles(c, 'ember', 4, 12, 2)
    fr.append(F(c, 260))
    c = R.draw(P(items=[held_hi(-10, '#ffb040')], arms=('out_up', 'out'), legs='wide', expr='angry', cape_sway=.5))
    fx.slash(c, 66, 58, 52, -100, -20, '#ffb040', 6); fx.particles(c, 'ember', 4, 12, 3)
    fr.append(F(c, 60))
    c = R.draw(P(items=[held_hi(80, '#ffb040')], arms=('front', 'front'), legs='wide', expr='angry', dy=1, cape_sway=-1))
    fx.slash(c, 66, 58, 52, -100, 70, '#ffb040'); fx.particles(c, 'ember', 5, 14, 3)
    fr.append(F(c, 90, ['flash', 'shake']))
    c = R.draw(P(items=[held_hi(80, '#ffb040')], arms=('front', 'front'), legs='wide', expr='grin', dy=1, cape_sway=-.5))
    fx.crack(c, 74, 125, 4, 6, 26, '#ffcf80'); fx.particles(c, 'ember', 6, 16, 4)
    fr.append(F(c, 300, ['shake'], say='...a new legend begins!'))
    c = R.draw(P(items=[held_hi(80)], arms=('front', 'front'), legs='wide', expr='grin', dy=.5))
    fx.crack(c, 74, 125, 4, 6, 26, '#c88a50'); fx.particles(c, 'ember', 6, 10, 5)
    fr.append(F(c, 200))
    c = R.draw(P(items=[held_hi(-60)], arms=('down', 'up'), expr='smile'))
    fx.particles(c, 'ember', 7, 8, 6)
    fr.append(F(c, 700))
    A['new_game'] = fr
    # LOAD GAME: rests at a bonfire memory, sword planted, embers rise, he stands
    fr = []
    planted = dict(kind='greatsword', hand='R', at=(66, 86), angle=90)
    for i in range(4):
        c = R.draw(P(items=[planted], arms=('front', 'front'), legs='crouch', expr='closed', dy=2, head_dy=.5 if i % 2 else 0))
        fx.particles(c, 'ember', 10, 6 + i * 3, i)
        fr.append(F(c, 240, say='The flame remembers...' if i == 0 else None))
    c = R.draw(P(items=[planted], arms=('front', 'front'), legs='crouch', expr='neutral', dy=2, glow='#ffb040'))
    fx.aura(c, '#ff9a3a', 4); fx.particles(c, 'ember', 11, 14, 4)
    fr.append(F(c, 220, ['flash']))
    c = R.draw(P(items=[planted], arms=('down', 'front'), expr='smirk', dy=1))
    fx.particles(c, 'ember', 12, 10, 5)
    fr.append(F(c, 160))
    c = R.draw(P(items=[planted], arms=('down', 'front'), expr='smirk'))
    fx.particles(c, 'ember', 12, 10, 6)
    fr.append(F(c, 300, say='Where we left off.'))
    fr.append(F(R.draw(P(items=[held_hi(-70)], arms=('hip', 'up'), expr='grin')), 700))
    A['load_game'] = fr
    # SETTINGS idle loop: leaning on sword, cape breathing, blink
    fr = []
    lean = dict(kind='greatsword', hand='R', at=(94, 82), angle=90)
    for i, (ex, sw, hd) in enumerate((('neutral', 0, 0), ('neutral', .5, 0), ('neutral', 1, .25), ('closed', 1, .25),
                                      ('neutral', .5, .25), ('neutral', 0, 0), ('smirk', -.5, 0), ('neutral', -.5, 0))):
        c = R.draw(P(items=[lean], arms=('hip', 'down'), expr=ex, cape_sway=sw, head_dy=hd))
        fx.particles(c, 'ember', 20, 5, i)
        fr.append(F(c, 300 if ex != 'closed' else 110))
    A['settings'] = fr
    # QUIT: points sword at the player, steps in, close-up, slashes the screen
    fr = []
    fr.append(F(R.draw(P(items=[lean], arms=('hip', 'down'), expr='shock')), 400, say='...Wait. You\'re LEAVING?'))
    c = R.draw(P(items=[dict(kind='greatsword', hand='R', angle=-45)], arms=('point', 'out_up'), expr='angry', legs='stepR'))
    fr.append(F(c, 600, say='The Demon Lord still breathes. The realm still burns.'))
    c = R.draw(P(items=[dict(kind='greatsword', hand='R', angle=-45, glow='#ff4020')], arms=('point', 'out_up'), expr='angry', legs='stepR', glow='#ff4020'))
    fx.aura(c, '#ff4020', 4); fx.particles(c, 'ember', 13, 10, 2)
    fr.append(F(c, 500, ['red_tint'], say='And YOU... you\'re reaching for the close button.'))
    cu = closeup(R, 'menace', '#ff4020')
    fr.append(F(cu, 700, ['shake'], say='I can see you, you know. Through the glass.'))
    c = cu.copy(); fx.slash(c, 122, 122, 136, 190, 235, '#ffb040', 10)
    fr.append(F(c, 50))
    c = cu.copy(); fx.slash(c, 122, 122, 136, 190, 280, '#ffb040', 12)
    fr.append(F(c, 90, ['flash']))
    c = cu.copy(); fx.slash(c, 122, 122, 136, 190, 280, '#ffb040', 12); fx.crack(c, 50, 50, 7, 9, 72)
    fr.append(F(c, 900, ['shake', 'crack'], say='Next time you quit, I cut the cord myself.'))
    A['quit'] = fr
    _LAST['action_fantasy'] = A
    return dict(
        id='action_fantasy', title='ACTION FANTASY', character=SPECS['action_fantasy']['name'],
        scene=('Dusk on the shattered ramparts of Castle Vharn. A torn crimson banner snaps in the wind, embers drift '
               'up from a burning valley below, and a cracked moon hangs behind the hero\'s flame-red hair. '
               'Palette: ember orange, steel blue, blood crimson.'),
        sprite_desc=('Kael Ashbrand - spiky flame-red hair, steel breastplate with gold trim, gauntlets, crimson cape, '
                     'an oversized greatsword strapped across his back that ignites when drawn.'),
        actions={
            'new_game': 'Pulls the greatsword off his back, raises it overhead as it ignites, then slams it down in a fiery arc that cracks the ground.',
            'load_game': 'Kneels at a remembered bonfire with the sword planted; embers rise, his eyes flare gold, he stands and shoulders the blade.',
            'settings': 'Idle loop: leans on the planted sword, cape breathing in the wind, occasional blink and smirk.',
            'quit': 'Points the sword straight at the player, eyes burning red, lunges into a close-up and slashes the screen open (crack + shake).',
        },
        anims=A,
        dialogue=dict(
            new_game=['By the Ashen Oath...', '...a new legend begins!'],
            load_game=['The flame remembers...', 'Where we left off.'],
            settings=dict(
                enter=['Tuning your gear? Smart. Even I sharpen my blade.', 'Settings, huh? Make it quick, the horde is marching.'],
                volume_up=['LOUDER! Let the war drums shake the mountains!'],
                volume_down=['Quiet... good. I can hear them sneaking up now.'],
                difficulty=['Hard mode? Finally, a worthy hero.', 'Easy mode? ...I won\'t tell anyone.'],
                controls=['Rebind whatever you like. My sword arm stays the same.'],
                text_speed=['Faster text, faster fights. I like you.'],
                idle=['*cracks knuckles*', 'My cape does this on its own. Don\'t ask.', 'Still here? The dragon isn\'t going to slay itself.'],
                back=['Back to the battlefield!'],
            ),
            quit=['...Wait. You\'re LEAVING?', 'The Demon Lord still breathes. The realm still burns.',
                  'And YOU... you\'re reaching for the close button.', 'I can see you, you know. Through the glass.',
                  'Next time you quit, I cut the cord myself.'],
        ))


# =============================================================== ROMANCE
def romance():
    R = Rig(SPECS['romance'])
    A = {}
    rose = lambda ang=-35: dict(kind='rose', hand='R', angle=ang)
    fr = []
    c = R.draw(P(arms=('back', 'back'), expr='neutral')); fx.particles(c, 'petal', 1, 4, 0)
    fr.append(F(c, 400))
    c = R.draw(P(arms=('back', 'back'), expr='smile', blush=True, head_dy=.25)); fx.particles(c, 'petal', 1, 6, 1)
    fr.append(F(c, 300, say='Oh! You\'re finally here...'))
    c = R.draw(P(arms=('back', 'chest'), items=[rose(-70)], expr='closed', blush=True, head_dy=.25)); fx.particles(c, 'petal', 1, 7, 2)
    fr.append(F(c, 160))
    c = R.draw(P(arms=('back', 'forward'), items=[rose()], expr='closed', blush=True))
    fx.particles(c, 'petal', 1, 8, 3)
    fr.append(F(c, 350, say='I... I picked this for you.'))
    for i in range(4):
        c = R.draw(P(arms=('back', 'forward'), items=[rose()], expr='happy', blush=True, head_dy=(0, .25, .5, .25)[i], hair_sway=(0, .5, 1, .5)[i]))
        fx.particles(c, 'petal', 1, 8, 4 + i); fx.particles(c, 'heart', 9, 2, i)
        fr.append(F(c, 200))
    c = R.draw(P(arms=('chest', 'chest'), expr='smile', blush=True)); fx.particles(c, 'heart', 9, 4, 4)
    fr.append(F(c, 700, say='Let\'s write our story from page one.'))
    A['new_game'] = fr
    fr = []
    for i, ex in enumerate(('neutral', 'neutral', 'closed', 'smile')):
        c = R.draw(P(arms=('front', 'front'), items=[dict(kind='letter', hand='R', at=(66, 82))], expr=ex, head_dy=1))
        fx.particles(c, 'petal', 2, 5, i)
        fr.append(F(c, 340 if ex != 'closed' else 120, say='Your last letter... I kept it.' if i == 0 else None))
    c = R.draw(P(arms=('chest', 'chest'), items=[dict(kind='letter', hand='R', at=(62, 78))], expr='happy', blush=True))
    fx.particles(c, 'heart', 3, 5, 0)
    fr.append(F(c, 400, say='I knew you\'d come back to me.'))
    for i in range(2):
        c = R.draw(P(arms=('chest', 'chest'), items=[dict(kind='letter', hand='R', at=(62, 78))], expr='happy', blush=True,
                     head_dy=.5 + i * .25, hair_sway=i))
        fx.particles(c, 'heart', 3, 6, 1 + i)
        fr.append(F(c, 300 + i * 300))
    A['load_game'] = fr
    fr = []
    for i, ex in enumerate(('smile', 'smile', 'smile', 'closed', 'smile', 'happy', 'happy', 'smile')):
        c = R.draw(P(arms=('back', 'back'), expr=ex, blush=i in (5, 6), head_dy=(0, .25, .5, .5, .25, 0, 0, 0)[i],
                     hair_sway=(0, .5, 1, 1, .5, 0, -.5, -.5)[i]))
        fx.particles(c, 'petal', 30, 6, i)
        fr.append(F(c, 300 if ex != 'closed' else 120))
    A['settings'] = fr
    # QUIT (yandere): dropped by quits_romance.py (REPLACE_QUIT = True); kept so the genre still works on its own
    fr = []
    c = R.draw(P(arms=('chest', 'chest'), expr='shock'))
    fr.append(F(c, 500, say='You\'re... going? Already?'))
    c = R.draw(P(arms=('chest', 'chest'), expr='sad', tear=True))
    fr.append(F(c, 600, say='But you promised. You PROMISED you\'d stay.'))
    c = R.draw(P(arms=('back', 'back'), expr='closed', head_dy=1)); fx.darken(c, .25)
    fr.append(F(c, 700, ['dim'], say='...'))
    c = R.draw(P(arms=('back', 'back'), expr='crazy', head_dy=1, blush=True)); fx.darken(c, .2)
    fr.append(F(c, 500, ['dim'], say='Hehe. It\'s okay. I understand.'))
    c = R.draw(P(arms=('back', 'up'), items=[dict(kind='knife', hand='R', angle=-90, color='#e0e6ee')], expr='crazy', blush=True))
    fx.sparkle(c, 90, 10, '#ffffff')
    fr.append(F(c, 400, ['red_tint']))
    cu = closeup(R, 'crazy', '#ff2a5a')
    fx.heart(cu, 12, 8, '#ff2a5a'); fx.heart(cu, 108, 100, '#ff2a5a')
    fr.append(F(cu, 900, ['red_tint', 'shake'], say='If you close this window, I\'ll just open it again. From YOUR side.'))
    c = cu.copy(); fx.crack(c, 18, 18, 9, 6, 48, '#ffb0c0')
    fr.append(F(c, 900, ['crack'], say='Forever means forever, darling. ♥'))
    A['quit'] = fr
    _LAST['romance'] = A
    return dict(
        id='romance', title='ROMANCE', character=SPECS['romance']['name'],
        scene=('A walled garden at golden hour. Cherry blossoms drift across a white gazebo, a fountain glitters, and '
               'the sky fades from peach to lavender. Soft bloom, pink petals, warm light.'),
        sprite_desc=('Elise Moreau - long wavy rose-pink hair with a red flower, white sundress with pink sash, '
                     'magenta eyes, permanent faint blush. Sweet... until you try to leave.'),
        actions={
            'new_game': 'Hides something behind her back, blushes, then holds out a rose to the player as petals and hearts float up.',
            'load_game': 'Reads your old letter, smiles, and hugs it to her chest - she knew you would come back.',
            'settings': 'Idle loop: sways shyly with hands behind her back, blinks, occasionally beams and blushes.',
            'quit': 'Shock, then tears, then her eyes go blank. She smiles, pulls a knife from behind her back, and fills the screen with a yandere grin as a heart cracks across the glass.',
        },
        anims=A,
        dialogue=dict(
            new_game=['Oh! You\'re finally here...', 'I... I picked this for you.', 'Let\'s write our story from page one.'],
            load_game=['Your last letter... I kept it.', 'I knew you\'d come back to me.'],
            settings=dict(
                enter=['Making things comfy for us? That\'s so sweet.', 'Take your time. I\'ll wait. I\'m very good at waiting.'],
                volume_up=['Turn it up! I want you to hear my heartbeat.'],
                volume_down=['Shh... just us now.'],
                difficulty=['Don\'t make it too hard... I want you to reach my route.', 'Hard mode? You\'d fight the world for me?'],
                controls=['As long as one button means "stay with Elise".'],
                text_speed=['Slow down... I want every word to last.'],
                idle=['*hums softly*', 'You have such nice eyes. I can tell from here.', 'Your webcam light is off, right? ...Right.'],
                back=['Back to us!'],
            ),
            quit=['You\'re... going? Already?', 'But you promised. You PROMISED you\'d stay.', '...', 'Hehe. It\'s okay. I understand.',
                  'If you close this window, I\'ll just open it again. From YOUR side.', 'Forever means forever, darling. ♥'],
        ))


# =============================================================== WUXIA
def wuxia():
    R = Rig(SPECS['wuxia'])
    A = {}
    sheath = dict(kind='jian', hand='L', at=(42, 90), angle=110, behind=True, color='#2e4a42')   # lacquered scabbard
    fr = []
    c = R.draw(P(items=[sheath], arms=('down', 'down'), expr='closed')); fx.particles(c, 'leaf', 1, 3, 0)
    fr.append(F(c, 400))
    c = R.draw(P(items=[sheath], arms=('front', 'front'), expr='closed', head_dy=.5)); fx.particles(c, 'leaf', 1, 4, 1)
    fr.append(F(c, 200))
    c = R.draw(P(items=[sheath], arms=('front', 'front'), expr='closed', head_dy=1)); fx.particles(c, 'leaf', 1, 4, 2)
    fr.append(F(c, 500, say='This humble one greets you.'))
    c = R.draw(P(items=[sheath], arms=('front', 'front'), expr='neutral')); fx.particles(c, 'leaf', 1, 4, 3)
    fr.append(F(c, 300))
    c = R.draw(P(items=[dict(kind='jian', hand='R', angle=-150, glow='#7af0e0')], arms=('down', 'out_up'), expr='angry', hair_sway=2, legs='wide'))
    fx.slash(c, 66, 66, 52, 200, 330, '#7af0e0'); fx.particles(c, 'leaf', 1, 6, 4)
    fr.append(F(c, 110, ['flash']))
    c = R.draw(P(items=[dict(kind='jian', hand='R', angle=-60, glow='#7af0e0')], arms=('down', 'out_up'), expr='angry', hair_sway=2.5, legs='wide'))
    fx.slash(c, 66, 66, 52, 260, 390, '#7af0e0', 6); fx.particles(c, 'qi', 2, 6, 4)
    fr.append(F(c, 70))
    c = R.draw(P(items=[dict(kind='jian', hand='R', angle=10, glow='#7af0e0')], arms=('down', 'out'), expr='angry', hair_sway=3, legs='wide'))
    fx.slash(c, 66, 66, 52, -30, 120, '#7af0e0'); fx.particles(c, 'qi', 2, 10, 5)
    fr.append(F(c, 120))
    c = R.draw(P(items=[dict(kind='jian', hand='R', angle=10)], arms=('down', 'out'), expr='smirk', hair_sway=1.5, legs='wide'))
    fx.particles(c, 'leaf', 3, 10, 6)
    fr.append(F(c, 200))
    c = R.draw(P(items=[dict(kind='jian', hand='R', angle=10)], arms=('down', 'out'), expr='smirk', hair_sway=.5, legs='wide'))
    fx.particles(c, 'leaf', 3, 10, 7)
    fr.append(F(c, 600, say='The jianghu awaits. Draw your blade.'))
    A['new_game'] = fr
    fr = []
    for i in range(4):
        c = R.draw(P(items=[sheath], arms=('front', 'front'), legs='crouch', expr='closed', dy=2, head_dy=.25 * (i % 2)))
        fx.particles(c, 'qi', 5, 4 + i * 3, i)
        if i >= 2:
            fx.aura(c, '#7af0e0', 2 + 2 * (i - 2), i)
        fr.append(F(c, 300, say='Circulating qi... recalling the path.' if i == 0 else None))
    c = R.draw(P(items=[sheath], arms=('front', 'front'), legs='crouch', expr='neutral', dy=2, glow='#7af0e0'))
    fx.aura(c, '#7af0e0', 8); fx.particles(c, 'qi', 6, 14, 4)
    fr.append(F(c, 300, ['flash']))
    c = R.draw(P(items=[sheath], arms=('back', 'back'), expr='neutral', dy=1, glow='#7af0e0')); fx.particles(c, 'qi', 6, 8, 5)
    fr.append(F(c, 150))
    c = R.draw(P(items=[sheath], arms=('back', 'back'), expr='smirk')); fx.particles(c, 'leaf', 7, 6, 6)
    fr.append(F(c, 700, say='My cultivation is intact. We continue.'))
    A['load_game'] = fr
    fr = []
    for i, ex in enumerate(('neutral', 'neutral', 'neutral', 'closed', 'neutral', 'neutral', 'smirk', 'neutral')):
        c = R.draw(P(items=[sheath], arms=('back', 'back'), expr=ex, hair_sway=(0, .5, 1, 1, .5, 0, -.5, -.5)[i]))
        fx.particles(c, 'leaf', 30, 5, i)
        fr.append(F(c, 300 if ex != 'closed' else 120))
    A['settings'] = fr
    fr = []
    fr.append(F(R.draw(P(items=[sheath], arms=('back', 'back'), expr='neutral')), 500, say='Leaving in the middle of a duel?'))
    c = R.draw(P(items=[sheath], arms=('back', 'back'), expr='angry', glow='#7af0e0')); fx.aura(c, '#7af0e0', 4)
    fr.append(F(c, 600, say='In the martial world, that is called... running.'))
    base = R.draw(P(items=[dict(kind='jian', hand='R', angle=10)], arms=('down', 'out'), expr='angry', legs='wide'))
    c = fx.ghost(Canvas(), base, .6)
    fr.append(F(c, 120, ['flash']))
    c = fx.ghost(Canvas(), base.shift(12, 0), .85)
    fr.append(F(c, 60))
    blank = Canvas(); fx.particles(blank, 'leaf', 9, 10, 3)
    fr.append(F(blank, 350, say='Behind you? No...'))
    cu = closeup(R, 'menace', '#7af0e0')
    fr.append(F(cu, 800, ['shake'], say='In front of you. Inside the glass.'))
    c = cu.copy(); fx.line_slash(c, 0, 70, 127, 54, '#7af0e0')
    fr.append(F(c, 120, ['flash']))
    c = fx.split(cu, 62, 8)
    fr.append(F(c, 1000, ['crack', 'shake'], say='Nine Heavens Severing Sword. Your screen has already been cut.'))
    A['quit'] = fr
    _LAST['wuxia'] = A
    return dict(
        id='wuxia', title='WUXIA', character=SPECS['wuxia']['name'],
        scene=('A moonlit bamboo forest above a misty gorge. Stalks sway, leaves spiral down, and a stone path leads to a '
               'mountain sect gate with red lanterns. Ink-wash greys, jade greens, single red accents.'),
        sprite_desc=('Lin Feng - black topknot with a jade hairpin and a long tail, white cross-collar hanfu robe with '
                     'jade sash, a slim jian with a red tassel worn at the hip.'),
        actions={
            'new_game': 'Performs a fist-and-palm salute with eyes closed, then draws the jian in two lightning qi-arcs and settles into stance.',
            'load_game': 'Meditates in a crouched lotus as jade qi spirals up around him; his eyes open glowing and he rises, hands behind his back.',
            'settings': 'Idle loop: hands clasped behind his back, hair tail swaying in the breeze, leaves drifting, calm blink.',
            'quit': 'Qi flares, he vanishes into an afterimage, reappears as a glowing close-up, and a single cut slices the screen in half.',
        },
        anims=A,
        dialogue=dict(
            new_game=['This humble one greets you.', 'The jianghu awaits. Draw your blade.'],
            load_game=['Circulating qi... recalling the path.', 'My cultivation is intact. We continue.'],
            settings=dict(
                enter=['A wise cultivator tends the root before the branch.', 'Adjust your meridians, friend.'],
                volume_up=['The thunder of a thousand sects!'],
                volume_down=['Silence. The way a true master moves.'],
                difficulty=['Higher difficulty? Your dao heart is firm.', 'Lower? Even masters began as outer disciples.'],
                controls=['Changing your stance? Water adapts to the vessel.'],
                text_speed=['Fast as a Lightning Step. Good.'],
                idle=['*a leaf lands on his sword; it splits in two*', 'Patience is also a technique.', 'Your posture is poor. Sit up.'],
                back=['Return to the path.'],
            ),
            quit=['Leaving in the middle of a duel?', 'In the martial world, that is called... running.', 'Behind you? No...',
                  'In front of you. Inside the glass.', 'Nine Heavens Severing Sword. Your screen has already been cut.'],
        ))


# =============================================================== REGRESSION
def regression():
    R = Rig(SPECS['regression'])
    A = {}
    watch = lambda: dict(kind='watch', hand='R', at=(82, 90))
    fr = []
    c = R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='closed'))
    fr.append(F(c, 500, say='...So this is turn one again.'))
    for i in range(6):
        c = Canvas(); fx.clock_ring(c, hand_a=i * 60, hand_b=i * 200)
        c.paste(R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='neutral', glow='#ffd040')))
        fr.append(F(c, 110, ['glitch'] if i == 5 else None))
    c = R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='smirk', glow='#ffd040')); fx.aura(c, '#ffd040', 4)
    fr.append(F(c, 120, ['flash', 'invert']))
    c = R.draw(P(arms=('hip', 'down'), expr='smirk'))
    fr.append(F(c, 700, say='This time, I already know how it ends.'))
    A['new_game'] = fr
    fr = []
    c = R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='neutral'))
    fr.append(F(c, 400, say='Rewinding to the last checkpoint.'))
    for i in range(5):
        c = Canvas(); fx.clock_ring(c, hand_a=-i * 72, hand_b=-i * 320, col='#8ab0ff')
        b = R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='closed', dx=(i % 2) - .5))
        c = fx.ghost(c, R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='closed', dx=.5 - (i % 2))), .5)
        c.paste(b)
        c = fx.glitch(c, i, 12, 4)
        fr.append(F(c, 110, ['glitch']))
    c = R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='neutral', glow='#ffd040'))
    fr.append(F(c, 600, say='Same day. Same rain. Same you.'))
    A['load_game'] = fr
    fr = []
    poses = [('chest', 'neutral', 0), ('chest', 'neutral', .25), ('chest', 'closed', .25), ('chest', 'neutral', 0),
             ('down', 'neutral', 0), ('down', 'smirk', 0), ('down', 'smirk', .25), ('chest', 'neutral', 0)]
    for i, (arm, ex, hd) in enumerate(poses):
        it = [watch()] if arm == 'chest' else []
        c = R.draw(P(arms=('hip', arm), items=it, expr=ex, head_dy=hd))
        fr.append(F(c, 300 if ex != 'closed' else 120))
    A['settings'] = fr
    fr = []
    c = R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='closed'))
    fr.append(F(c, 600, say='Ah. You\'re quitting again.'))
    c = R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='neutral', glow='#ffd040'))
    fr.append(F(c, 700, say='This is attempt #1,043. I\'ve counted every one.'))
    # time rewinds: frames jitter backwards
    for i in range(3):
        c = Canvas(); fx.clock_ring(c, hand_a=-i * 120, hand_b=-i * 360, col='#ffd040')
        c.paste(R.draw(P(arms=('hip', 'chest'), items=[watch()], expr='menace', glow='#ffd040', dx=-i)))
        fr.append(F(fx.glitch(c, 10 + i, 16, 8), 110, ['glitch', 'invert'] if i == 1 else ['glitch']))
    cu = Canvas(); fx.clock_ring(cu, hand_a=330, hand_b=355, col='#ffd040'); cu.paste(closeup(R, 'menace', '#ffd040'))
    fr.append(F(cu, 900, ['shake'], say='Every time you leave, I turn back the clock...'))
    c = fx.glitch(cu, 99, 20, 10)
    fr.append(F(c, 900, ['glitch', 'static'], say='...and you always, ALWAYS come back. See you in a minute.'))
    A['quit'] = fr
    _LAST['regression'] = A
    return dict(
        id='regression', title='REGRESSION', character=SPECS['regression']['name'],
        scene=('A rain-frozen city street at the exact second of the world\'s end: raindrops hang in the air, a cracked '
               'clock tower looms, and a golden dial ticks backward across the sky. Desaturated greys with gold light.'),
        sprite_desc=('Seo Jin-woo, the Regressor - messy dark-indigo hair with a single white streak, gold eyes, long '
                     'black coat over a grey shirt, holding a brass pocket watch that rewinds time.'),
        actions={
            'new_game': 'Opens the pocket watch with eyes closed; a giant golden clock spins up behind him, time snaps (flash/invert) and he smirks - turn one.',
            'load_game': 'The clock spins in reverse in blue, his afterimages stutter and glitch backward, landing on the saved moment.',
            'settings': 'Idle loop: flips the pocket watch open and shut, glances at the player, bored-smirk.',
            'quit': 'Counts your quit attempts, rewinds time with glitching afterimages, then a gold-eyed close-up inside the clock promises you\'ll come back.',
        },
        anims=A,
        dialogue=dict(
            new_game=['...So this is turn one again.', 'This time, I already know how it ends.'],
            load_game=['Rewinding to the last checkpoint.', 'Same day. Same rain. Same you.'],
            settings=dict(
                enter=['You changed these last loop too.', 'Go ahead. I\'ve seen every combination.'],
                volume_up=['Louder? In loop #212 that broke your speakers.'],
                volume_down=['Quieter. Good. You chose that in 87% of loops.'],
                difficulty=['Hard? You die on floor 3. Trust me.', 'Easy is fine. Survival is the only stat that matters.'],
                controls=['You\'re going to put dodge on Space. You always do.'],
                text_speed=['Skip the text. I\'ve read it a thousand times.'],
                idle=['*click... click... click* (the watch)', 'Tick. Tock.', 'In 4 seconds, you\'ll move your mouse.'],
                back=['Back to the timeline.'],
            ),
            quit=['Ah. You\'re quitting again.', 'This is attempt #1,043. I\'ve counted every one.',
                  'Every time you leave, I turn back the clock...', '...and you always, ALWAYS come back. See you in a minute.'],
        ))


# =============================================================== HORROR
def horror():
    R = Rig(SPECS['horror'])
    A = {}
    doll = dict(kind='doll', hand='R', at=(74, 82))
    fr = []
    blank = Canvas()
    fr.append(F(blank, 500, ['blackout']))
    c = R.draw(P(arms=('down', 'down'))); fx.darken(c, .7)
    fr.append(F(c, 90, ['flicker']))
    fr.append(F(Canvas(), 300, ['blackout']))
    c = R.draw(P(arms=('down', 'down'), head_dy=1)); fx.darken(c, .3)
    fr.append(F(c, 400, ['flicker'], say='You opened the door.'))
    c = R.draw(P(arms=('down', 'forward'), items=[doll], head_dy=1)); fx.darken(c, .2)
    fr.append(F(c, 600, say='Will you play with me?'))
    c = R.draw(P(arms=('down', 'forward'), items=[doll], head_dy=1.25)); fx.noise(c, .06, 3)
    fr.append(F(c, 500, ['static'], say='Until the morning?'))
    A['new_game'] = fr
    fr = []
    c = R.draw(P(arms=('down', 'down'))); fx.darken(c, .5); fx.noise(c, .1, 1)
    fr.append(F(c, 300, ['static']))
    c = R.draw(P(arms=('down', 'down'), head_dy=1)); fx.noise(c, .05, 2)
    fr.append(F(fx.glitch(c, 2, 12, 5), 300, ['glitch'], say='You came back.'))
    fr.append(F(Canvas(), 200, ['blackout']))
    for i, L in enumerate((4, 9, 14)):
        c = R.draw(P(arms=('down', 'down'), dy=1, head_dy=1)); fx.drip(c, 54, 54, L); fx.drip(c, 74, 58, max(2, L - 6))
        fr.append(F(c, 700 if i == 2 else 220, ['flicker'] if i == 2 else None,
                    say='I kept your place warm. It was so cold without you.' if i == 0 else None))
    A['load_game'] = fr
    fr = []
    for i in range(7):
        c = R.draw(P(arms=('down', 'down'), head_dy=(0, 0, 0, 1, 1, .5, 0)[i]))
        if i == 3:
            c = fx.glitch(c, i, 8, 3)
        fr.append(F(c, (500, 500, 500, 90, 500, 160, 500)[i], ['glitch'] if i == 3 else None))
    A['settings'] = fr
    fr = []
    c = R.draw(P(arms=('down', 'down'), head_dy=1))
    fr.append(F(c, 700, say='Where are you going?'))
    fr.append(F(Canvas(), 250, ['blackout']))
    c = R.draw(P(arms=('forward', 'forward'), dy=1)); fx.noise(c, .08, 5)
    fr.append(F(c, 350, ['static', 'flicker'], say='There is no "quit" in Room 13.'))
    fr.append(F(Canvas(), 200, ['blackout']))
    cu = closeup(R, 'menace', '#ff2030')
    fr.append(F(cu, 900, ['shake', 'red_tint'], say='I\'m not in the game anymore.'))
    c = cu.copy(); fx.handprint(c, 12, 72); fx.handprint(c, 92, 16); fx.drip(c, 26, 110, 12); fx.drip(c, 106, 54, 16)
    fr.append(F(c, 900, ['static'], say='Don\'t look at the screen. Look behind you.'))
    c = c.copy(); fx.noise(c, .35, 7)
    fr.append(F(c, 700, ['static', 'blackout_after']))
    A['quit'] = fr
    _LAST['horror'] = A
    return dict(
        id='horror', title='HORROR', character=SPECS['horror']['name'],
        scene=('A rotting hotel corridor lit by one buzzing fluorescent tube that keeps dying. Door 13 hangs open into '
               'pure black, the wallpaper peels, and something dark seeps across the carpet. Sickly greens, bone white, deep red.'),
        sprite_desc=('The Girl in Room 13 - corpse-pale skin, floor-length black hair hanging over her face with one '
                     'red eye showing through, a stained white nightgown, barefoot, clutching a stitched doll.'),
        actions={
            'new_game': 'Blackout, flicker - she appears, vanishes, appears closer, tilts her head, and offers you her doll.',
            'load_game': 'She glitches into existence through static, steps closer in the dark, blood starting to drip from beneath her hair.',
            'settings': 'Idle loop: stands perfectly still... then a single-frame twitch/glitch, her head tilting.',
            'quit': 'Blackout, she crawls closer, then her face slams into the screen; bloody handprints smear the glass and static swallows everything.',
        },
        anims=A,
        dialogue=dict(
            new_game=['You opened the door.', 'Will you play with me?', 'Until the morning?'],
            load_game=['You came back.', 'I kept your place warm. It was so cold without you.'],
            settings=dict(
                enter=['Are you making it brighter? It won\'t help.', 'I like watching you change things.'],
                volume_up=['Louder. So you can hear me breathing.'],
                volume_down=['Quieter... now you can hear the scratching. In your walls.'],
                difficulty=['Easy, hard... I\'ll find you either way.'],
                controls=['None of your buttons make me go away.'],
                text_speed=['Slow... slow... I have all night.'],
                idle=['...', '*the lights flicker*', 'Your room is very dark too.'],
                back=['Come back. Come back. Come back.'],
            ),
            quit=['Where are you going?', 'There is no "quit" in Room 13.', 'I\'m not in the game anymore.',
                  'Don\'t look at the screen. Look behind you.'],
        ))


if __name__ == '__main__':      # self-check: every world (genre + its quits) fits one <= 254 colour palette, at 128x128
    import quits, genres_a as G       # the module quits_* import (not __main__), so finish() sees _LAST
    for fn in (G.action_fantasy, G.romance, G.wuxia, G.regression, G.horror):
        g = quits.extend(fn())
        cols = {p for fr in g['anims'].values() for f in fr for row in f['cv'].px for p in row if p is not None}
        assert all(f['cv'].w == f['cv'].h == 128 for fr in g['anims'].values() for f in fr), g['id']
        assert len(cols) <= 254, (g['id'], len(cols))
        print(g['id'], len(g['anims']), 'anims', sum(len(v) for v in g['anims'].values()), 'frames', len(cols), 'colours')
