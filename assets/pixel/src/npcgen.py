"""Procedural NPC generator: "the world describes it, the kit draws it".

    npc_spec(world_key, npc_id, npc_words, faction_id=None, faction_words=(), world_words=(), role_words=(),
             lens=None, equip=None)
        -> spec -> kit64.compose(spec, atlas) -> 64x96 theatre figure (HD art 2; the 32x48 rig_small kit is legacy)

No genre tables. The word lists come straight from the save (an NPC's look / appearance prose, its role line, the
faction's and the world's own description, the campaign's genre lens, the hero's equipped items); `tokenize` turns
them into the kit's plain-word tags and the parts whose tags they hit win, in the order
equipment > npc words > faction livery > role words > world words > seed.
GENRE FILTER: the campaign's ambiences (genre lens + world words) are a hard fence: a part at home elsewhere is never
handed out by the seed, a role or a livery; only the person's own words (or equipment) naming it bring it in.
Deterministic, integer-only, data-driven: everything below the hashing reads only npc/atlas.json + npc/vocab.json.
See docs/features/npc-generator.md.

    python npcgen.py            # writes npc/atlas.json, npc/vocab.json, npc/test_vectors.json, previews/npcgen/*.png
    NPCGEN_ATLAS=<raw kit64 atlas.json> python npcgen.py    # dev: skip the 20 s kit64.atlas() (same result)
"""
import hashlib, json, os, re, sys
from collections import Counter
import kit64 as RS           # the 64x96 kit (two bodies, armor layer, gendered drawings); rig_small = legacy 32x48
import npc_vocab
import livery as LV          # faction colours shared with the room composer: a sect's people match its hall
import wordread as WR        # THE word reader, shared with the room composer and the apps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE = os.path.join(os.path.dirname(os.path.dirname(ROOT)), 'Test_Games', 'Test_3_Game', 'games', 'the-hundredth-wish')   # read-only proof input


def _kit():
    cache = os.environ.get('NPCGEN_ATLAS')
    raw = json.load(open(cache, encoding='utf-8')) if cache and os.path.exists(cache) else RS.atlas()
    return npc_vocab.normalize(raw)


AT = _kit()                          # what a port loads from npc/atlas.json
V = npc_vocab.build(AT)              # what a port loads from npc/vocab.json


def _index():
    global TAGS, STOP, AMBIENCE, WORDS, THINGS
    TAGS, STOP, AMBIENCE, THINGS = set(V['tags']), set(V['stop']), set(V['ambience']), set(V['slot'])
    WORDS = {k: (set(p.get('tags', ())), set(p.get('roles', ())), set(p.get('at', ()))) for k, p in AT['parts'].items()}


_index()


# ------------------------------------------------------------------------------------------------ hashing
def fnv1a32(data: bytes) -> int:     # same as python/rpgtui/ui/hud.py
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


def roll(seed: int, key: str) -> int:
    """Stateless per-trait random: fmix32(fnv1a32("<seed>:<key>")). Adding a trait never reshuffles the others."""
    h = fnv1a32(f'{seed}:{key}'.encode())
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= h >> 16
    return h


def pick(seed, key, items, weights=None):
    if not items:
        return None
    if weights is None:
        return items[roll(seed, key) % len(items)]
    r = roll(seed, key) % sum(weights)
    for it, w in zip(items, weights):
        r -= w
        if r < 0:
            return it


def chance(seed, key, pct):
    return roll(seed, key) % 100 < pct


# ------------------------------------------------------------------------------------------------ words -> tags
def words(text):
    """Base tokens (wordread.tokenize = the app's looks.tokenize): fold, lower-case, split, drop short and stop words."""
    return [t for x in WR._strings(text) for t in WR.tokenize(x)]


def read(text, world=False, own=False):
    """THE tokenizer (wordread.read with this kit's tables) -> (tags in order, REPEATS KEPT; removed tags).
    Colour binding and emphasis need the repeats; the room kit de-duplicates. world=True resolves the ambience.
    own=True (a person's own look and role words): possessives, bound and loose adjectives (wordread 6b, 6c).
    A tag in vocab.up ("katana", "samurai": words that name parts of their own) is followed by its wider tag
    ("sword", "silk"), in both lists."""
    if own:
        tags, no = WR.read(text, TAGS, V['syn'], STOP, V['colors'], (), THINGS, V['bound'], V['loose'])
    else:
        tags, no = WR.read(text, TAGS, V['syn'], STOP, V['colors'], AMBIENCE if world else ())
    up = V['up']
    return [u for t in tags for u in ((t, up[t]) if t in up else (t,))], \
        [u for t in no for u in ((t, up[t]) if t in up and up[t] != t else (t,))]


def tokenize(text, world=False):
    return read(text, world)[0]


def ambience(world_words=(), lens=None):
    """The campaign's ambiences: the world's words (+ their vocab.up), plus the genre lens (CAMPAIGN.md `genre_lens:`)
    through vocab.lens; a lens that is no key there is read as world words. Empty = no fence (today's behaviour)."""
    amb = set(tokenize(world_words, world=True)) & AMBIENCE
    if lens:
        key = '-'.join(WR.toks(lens)) if isinstance(lens, str) else ''
        amb |= set(V['lens'][key]) if key in V['lens'] else set(tokenize(lens, world=True)) & AMBIENCE
    return amb


def colours(tags):
    """Colour words bind to the tag right after them: [(colour, slot | None)] in order. In a run of colours the first
    takes the tag's slot, the others the accent ('red and gold robes'); a run with no slot-bearing tag after it is loose."""
    C, slot_of, out, i = V['colors'], V['slot'], [], 0
    while i < len(tags):
        if tags[i] not in C:
            i += 1
            continue
        j = i
        while j < len(tags) and tags[j] in C:
            j += 1
        slot = slot_of.get(tags[j]) if j < len(tags) else None
        out.append((tags[i], slot))
        out += [(c, 'a' if slot else None) for c in tags[i + 1:j]]
        i = j
    return out


def hexof(colour, slot=None):
    return V['colors_by_slot'].get(slot, {}).get(colour) or V['colors'][colour]


def weight(layer, name, wset, amb):
    """How readily the seed hands this part out in this world (the genre fence itself is home(), not this)."""
    p = AT['parts'][f'{layer}/{name}']
    tags, roles, at = WORDS[f'{layer}/{name}']
    w = V['weight'].get(f'{layer}/{name}', V['rare_weight'] if p.get('rare') else V['base_weight'])
    if wset & (tags | roles | at):
        w *= V['world_boost']
    return w


def _hits(layer, name, cnt, roles=True):
    """How often the words (a Counter of tags) name this part: a word said three times counts three times."""
    tags, rl, _ = WORDS[f'{layer}/{name}']
    return sum(cnt[t] for t in (tags | rl if roles else tags) if t in cnt)


# ------------------------------------------------------------------------------------------------ faction livery
def _home(layer, names, amb):
    """The parts at home in this world: no ambience of their own, or one the world names."""
    return [n for n in names if not WORDS[f'{layer}/{n}'][2] or WORDS[f'{layer}/{n}'][2] & amb] if amb else names


def livery(world_key, faction_id, faction_words=(), world_words=(), lens=None):
    """Shared look of an organisation: uniform cut, 2-3 colours, a uniform accessory (belt, badge, sash ...), maybe
    armor. Its own words first, then fnv1a32(world|faction). Only parts at home in the campaign (genre fence)."""
    F, wset = tokenize(faction_words), set(tokenize(world_words, world=True))
    fcnt, amb = Counter(F), ambience(world_words, lens)
    s = fnv1a32(f'{world_key}|{faction_id}'.encode())
    P, C = AT['parts'], AT['categories']

    def best(layer, names, key, roles=True):
        """the names the faction's words hit hardest (a tag 3 per mention, a role 2, an ambience 1), else all; the seed
        picks. Only parts at home in the world (a must-have layer keeps the others when no part is at home)."""
        names = _home(layer, names, amb) or ([] if layer in V['optional'] else names)
        sc = [3 * _hits(layer, n, fcnt, False) + (2 * (_hits(layer, n, fcnt) - _hits(layer, n, fcnt, False)) +
              sum(fcnt[t] for t in WORDS[f'{layer}/{n}'][2] if t in fcnt) if roles else 0) for n in names]
        hit = bool(names and max(sc))
        top = [n for n, c in zip(names, sc) if c == max(sc)] if hit else names
        return pick(s, key, top, [weight(layer, n, wset, amb) for n in top]), hit

    torso, _ = best('torso', [n for n in C['torso'] if P[f'torso/{n}'].get('livery') and not P[f'torso/{n}'].get('g')], 'torso')
    tp, tat = P[f'torso/{torso}'], WORDS[f'torso/{torso}'][2]

    def dress(layer, names, skip):
        """The torso sets the dress code: parts with no ambience or one it shares; no part marked for a role the
        faction does not have (track pants, greaves); none of the ones no uniform has (shorts, bare feet).
        A part the faction's words name is always in."""
        fr = set(fcnt)
        ok = [n for n in names if _hits(layer, n, fcnt, False) or
              (n not in skip and (not WORDS[f'{layer}/{n}'][1] or WORDS[f'{layer}/{n}'][1] & fr)
               and (not tat or not WORDS[f'{layer}/{n}'][2] or WORDS[f'{layer}/{n}'][2] & tat))]
        return ok or names

    lows = [n for n in C['lower'] if tp.get('kind', 'top') in P[f'lower/{n}'].get('fits', tp.get('kind', 'top')).split()
            and not P[f'lower/{n}'].get('g') and not P[f'lower/{n}'].get('pal')]
    emb = [n for n in C['emblem'] if P[f'emblem/{n}'].get('kind') != 'straps' and not P[f'emblem/{n}'].get('g')]
    if not any(_hits('emblem', n, fcnt, False) for n in emb):           # no accessory named: by what the faction is
        pool = {e for t in fcnt for e in V['emblem_for'].get(t, ())}
        emb = [n for n in emb if n in pool] if pool else [n for n in emb if n not in V['emblem_grim']]
    parts = {'torso': torso, 'lower': best('lower', dress('lower', lows, V['livery_no_lower']), 'lower')[0] or 'pants',
             'sleeves': best('sleeves', tp.get('arms', 'sleeve').split() or ['sleeve'], 'arms')[0] or 'sleeve',
             'footwear': best('footwear', dress('footwear', C['footwear'], V['livery_no_foot']), 'foot')[0]}
    e = best('emblem', emb, 'emblem')[0]
    if e:
        parts['emblem'] = e
    if tp.get('kind') != 'armor':           # armor over the uniform: named by the faction, or by what it is (guards)
        arm = [n for n in C['armor'] if P[f'armor/{n}'].get('livery')]
        name, hit = best('armor', arm, 'armor')
        named = any(_hits('armor', n, fcnt, False) for n in arm)
        if name and hit and (named or chance(s, 'armor?', V['presence']['faction_armor'])):
            parts['armor'] = name
    for layer, shared, pct in (('headwear', 'livery_hats', 'faction_hat'), ('back', 'livery_backs', 'faction_back')):
        ok = [n for n in C[layer] if not P[f'{layer}/{n}'].get('noface') and not P[f'{layer}/{n}'].get('g')]
        name, hit = best(layer, ok, layer, roles=False)       # a hat / back the words NAME is always part of the uniform ...
        if hit and 'emblem' in parts and WORDS[f'{layer}/{name}'][0] & WORDS[f"emblem/{parts['emblem']}"][0] & set(fcnt):
            hit = False                                       # ... unless that word already became the accessory
        if not hit:                                           # otherwise only some factions share one (role words steer which)
            name = best(layer, V[shared], layer)[0] if chance(s, layer + '?', V['presence'][pct]) else None
        if name:
            parts[layer] = name
    # colours: livery.colours() is shared with the room composer (colour words in the faction's raw words win over the hash)
    col = LV.colours(s, words(faction_words) + ([] if faction_words else words(faction_id)))
    c1, c2, ca = col['primary'], col['secondary'], col['accent']
    pal = {'t': c1, 'u': c2, 'a': ca, 'g': ca, 'y': ca, 'k': c2, 'c': c2 if roll(s, 'hatc') % 2 else c1,
           'b': c1 if tp.get('onepiece') else pick(s, 'bottom', V['livery_bottom'] + [c2]), 'o': pick(s, 'boots', V['boots'][:4])}
    return {'faction_id': faction_id, 'words': F, 'parts': parts, 'pal': pal}


def equipment(equip):
    """The hero's equipped items (STATE.md `equipped` row: slot -> item name) -> ({layer: [Counter of the item's tags],
    in slot order}, all their tags in slot order, layers whose slots are given and all empty)."""
    E, tags, bare = {}, [], set()
    if not equip:
        return E, tags, bare
    eq = dict(equip)
    for slot, layers in V['equip_slots']:
        t = read(eq.get(slot) or '', own=True)[0]
        tags += t
        for layer in layers:
            if t:
                E.setdefault(layer, []).append(Counter(t))
    for layer in V['equip_bare']:
        slots = [sl for sl, ls in V['equip_slots'] if layer in ls]
        if any(sl in eq for sl in slots) and not any(eq.get(sl) for sl in slots):    # (STATE.md has no both-hands key)
            bare.add(layer)
    return E, tags, bare


# ------------------------------------------------------------------------------------------------ the generator
def npc_spec(world_key, npc_id, npc_words=(), faction_id=None, faction_words=(), world_words=(), role_words=(), lens=None,
             equip=None):
    lines = [npc_words or ''] if isinstance(npc_words, str) or npc_words is None else list(npc_words)
    field = lambda x: x.split(':', 1)[0].strip().lower() if ':' in x else ''
    look = [x for x in lines if field(x) not in V['about']]          # `identity:` / `pronouns:` lines: who, never drawn
    (N, NO), R, Wd = read(look, own=True), read(role_words, own=True)[0], tokenize(world_words, world=True)
    rset, wset = set(R), set(Wd)
    off = set(NO)                                                    # "no hat", "clean-shaven": never drawn, whoever asks
    off_layers = {V['no_layer'][t] for t in NO if t in V['no_layer']}
    ncnt, rcnt = Counter(N), Counter(N + R)
    mod = set(V['modifiers'])
    spoken = {t for i, t in enumerate(N) if not (i and V['up'].get(N[i - 1]) == t)}   # not inserted by vocab.up
    amb = ambience(world_words, lens)                                # the genre fence (empty: no fence)
    E, EQ, bare = equipment(equip)
    s = fnv1a32(f'{world_key}|{npc_id}'.encode())
    P, C, pr = AT['parts'], AT['categories'], V['presence']

    def trait(kind):                      # the first npc word, then role word, that names this trait
        for t in N + R:
            if V['person'].get(t, ('',))[0] == kind:
                return V['person'][t][1]

    def sex(texts):                       # the pronouns and gendered nouns: the side named more often, else None
        n = Counter(V['gender'].get(t) for x in texts for t in WR.toks(x))
        return 'f' if n['f'] > n['m'] else 'm' if n['m'] > n['f'] else None

    said = [V['gender'][t] for x in lines if field(x) in ('pronouns', 'gender') for t in WR.toks(x.split(':', 1)[1])
            if t in V['gender']]
    rl = [role_words or ''] if isinstance(role_words, str) or role_words is None else list(role_words)
    # a `pronouns:` line wins; then her / his own words, the role's, a female / male tag; else 'x' = unknown: the male
    # body with no part that reads male or female (never a coin flip: a wrong guess puts a beard on a woman)
    g = (said or [None])[0] or sex(lines) or sex(rl) or trait('g') or 'x'
    age = trait('age') or pick(s, 'age', [a for a, _ in V['age_weights']], [w for _, w in V['age_weights']])
    kid = age == 'child'
    parts, why = {}, {}

    def banned(layer, name):
        return layer in off_layers or bool(WORDS[f'{layer}/{name}'][0] & off)

    def home(layer, n):
        return not amb or not WORDS[f'{layer}/{n}'][2] or bool(WORDS[f'{layer}/{n}'][2] & amb)

    def named(layer, n, cnt, gate=False):
        """How strongly the words name this part: a noun 2 per mention, a style word (vocab.modifiers) 1. gate (optional
        layers): 0 unless a noun the person actually said hits it ("a cyber jacket" puts no cyber helmet on, "a katana"
        no sword on the back: the wider tag vocab.up inserts is not said)."""
        tags = WORDS[f'{layer}/{n}'][0]
        if gate and not any(t in cnt and t not in mod and t in spoken for t in tags):
            return 0
        return sum(cnt[t] * (1 if t in mod else 2) for t in tags if t in cnt)

    def choose(layer, kind=None, key=None, dress=None, cnt=None, skip=()):
        """-> (name, source). Equipment words for this layer win; then npc words on the part's tags; then role words
        (and npc words that name a role) on tags + roles; else the world-weighted seed. Presentation / age / fit only
        filter parts nobody asked for. GENRE FENCE: role and seed pick only parts at home in the campaign's ambiences;
        when none is, a must-have layer keeps the others and an optional layer stays empty.
        dress = the torso's ambience: seeded legs and shoes go with it. cnt replaces the npc words (minus what another
        layer took); skip = names the role / seed must not hand out."""
        for ec in E.get(layer, ()):
            sc = [named(layer, n, ec) for n in C[layer]]
            if max(sc):
                top = [n for n, c in zip(C[layer], sc) if c == max(sc)]
                top = [n for n in top if n in ec] or [n for n in top if home(layer, n)] or top     # "pistol" is the pistol
                return pick(s, key or layer, top, [weight(layer, n, wset, amb) for n in top]), 'equip'
        if layer in off_layers:
            return None, 'seed'
        nc = ncnt if cnt is None else cnt
        if layer in V['need'] and not set(V['need'][layer]) & set(nc):
            nc = Counter()
        names = []
        for n in C[layer]:
            p = P[f'{layer}/{n}']
            if not _hits(layer, n, nc, roles=False):
                if (p.get('g') and p['g'] != g) or (p.get('age') and age not in p['age'].split()):
                    continue
                if kind and kind not in p.get('fits', kind).split():
                    continue
            names.append(n)
        names = [n for n in names if not banned(layer, n)] or names
        sc = [named(layer, n, nc, layer in V['optional']) for n in names]
        if names and max(sc):
            top = [n for n, c in zip(names, sc) if c == max(sc)]
            top = [n for n in top if n in spoken] or [n for n in top if home(layer, n)] or top   # the part named, else
            return pick(s, key or layer, top, [weight(layer, n, wset, amb) for n in top]), 'npc'
        fenced = [n for n in names if home(layer, n) and n not in skip]
        if not fenced and layer not in V['optional']:
            fenced = [n for n in names if n not in skip] or names
        rc = rcnt if cnt is None else cnt + Counter(R)
        sc = [_hits(layer, n, rc) for n in fenced]
        if fenced and max(sc):
            top = [n for n, c in zip(fenced, sc) if c == max(sc)]
            return pick(s, key or layer, top, [weight(layer, n, wset, amb) for n in top]), 'role'
        if dress:
            fenced = [n for n in fenced if not WORDS[f'{layer}/{n}'][2] or WORDS[f'{layer}/{n}'][2] & dress] or fenced
        return pick(s, key or layer, fenced, [weight(layer, n, wset, amb) for n in fenced]), 'seed'

    def put(layer, name, src):
        if name:
            parts[layer], why[layer] = name, src

    def opt(layer, base=None, allow_role=True, skip=()):
        name, src = choose(layer, skip=skip)
        if src == 'role' and not allow_role:
            name, src = None, 'seed'
        if src in ('seed', 'role') and layer in bare:          # the hero's slot is empty: nothing seeded there
            return
        pct = 100 if src in ('npc', 'equip') else pr[f'{layer}_role'] if src == 'role' else pr[base or layer]
        if name and chance(s, layer + '?', pct):
            put(layer, name, src)

    # ---- face + hair (always individual)
    put('head', *choose('head'))
    put('nose', *choose('nose'))
    put('hair', *choose('hair'))
    put('eyes', *choose('eyes'))
    put('mouth', *choose('mouth'))
    opt('brows')
    name, src = choose('facial')
    if name and src == 'npc':             # facial hair only when the person's own words ask for it: never seeded
        put('facial', name, src)
        if why['head'] == 'seed' and parts['head'] in V['beard_heads_off']:
            parts['head'] = 'oval'        # beards are fitted to the common jaws
    name, src = choose('mark')
    if src == 'seed' and age == 'elder' and not banned('mark', 'wrinkles') and roll(s, 'wr') % 2:
        put('mark', 'wrinkles', 'seed')
    elif chance(s, 'mark?', 100 if src == 'npc' else pr['mark_role'] if src == 'role' else pr['mark']):
        put('mark', name, src)
    opt('feature')
    opt('ink', allow_role=not kid)
    opt('tattoo', allow_role=not kid)
    if kid:
        for layer in ('ink', 'tattoo'):
            if why.get(layer) == 'seed':
                del parts[layer], why[layer]
    opt('facewear')
    # ---- outfit: equipment, the NPC's own words, else the faction's livery, else role / world / seed
    liv = livery(world_key, faction_id, faction_words, world_words, lens) if faction_id else None
    lp = liv['parts'] if liv else {}
    fac = lambda layer: layer in lp and not banned(layer, lp[layer])     # the livery has this layer and nobody said "no"
    # armor (worn OVER the outfit): equipment / own words; the livery's; a role's at the role chance; rarely the seed
    name, src = choose('armor')
    if src in ('npc', 'equip'):
        put('armor', name, src)
    elif liv and fac('armor') and 'armor' not in bare:
        put('armor', lp['armor'], 'faction')
    elif not kid and 'armor' not in bare and chance(s, 'armor?', pr['armor_role'] if src == 'role' else pr['armor']):
        put('armor', name, src)
    took = WORDS[f"armor/{parts['armor']}"][0] if why.get('armor') in ('npc', 'equip') else set()
    no_armor = [n for n in C['torso'] if P[f'torso/{n}'].get('kind') == 'armor'] if 'armor' in parts else []
    name, src = choose('torso', cnt=Counter({t: c for t, c in ncnt.items() if t not in took}) if took else None, skip=no_armor)
    put('torso', *((lp['torso'], 'faction') if liv and src not in ('npc', 'equip') and fac('torso') else (name, src)))
    tp, tat = P[f"torso/{parts['torso']}"], WORDS[f"torso/{parts['torso']}"][2]
    uniform = why['torso'] == 'faction'
    name, src = choose('sleeves')
    if src in ('npc', 'equip'):
        put('sleeves', name, src)
    elif uniform and fac('sleeves'):
        put('sleeves', lp['sleeves'], 'faction')
    else:
        arms = (P[f"armor/{parts['armor']}"].get('arms', '') if 'armor' in parts else '').split() or \
            tp.get('arms', '').split() or V['default_arms']
        arms = [a for a in arms if f'sleeves/{a}' in P and not banned('sleeves', a)] or arms
        arms = [a for a in arms if home('sleeves', a)] or [a for a in V['default_arms'] if home('sleeves', a)] or arms
        put('sleeves', pick(s, 'sleeves', arms, [weight('sleeves', a, wset, amb) for a in arms]), 'seed')
    name, src = choose('lower', kind=tp.get('kind', 'top'), dress=tat)
    pair = V['pairs'].get(parts['torso'])
    if src in ('npc', 'equip'):
        put('lower', name, src)
    elif uniform and fac('lower'):
        put('lower', lp['lower'], 'faction')
    elif pair and not banned('lower', pair) and (why['torso'] in ('npc', 'equip') or home('lower', pair) and
                                                  P[f'lower/{pair}'].get('g', g) == g):
        put('lower', pair, 'pair')                          # the skirt the dress / robe top is drawn to go with
    else:
        put('lower', name or 'pants', src)
    name, src = choose('footwear', dress=tat)
    put('footwear', *((lp['footwear'], 'faction') if liv and src not in ('npc', 'equip') and fac('footwear') else (name, src)))
    for layer in ('headwear', 'back'):
        name, src = choose(layer)
        if src in ('seed', 'role') and layer in bare:
            continue
        if liv and src not in ('npc', 'equip'):
            if fac(layer):
                put(layer, lp[layer], 'faction')
            elif layer not in lp and chance(s, layer + '?', pr[f'{layer}_role'] if src == 'role' else pr[f'member_{layer}']):
                put(layer, name, src)
        elif chance(s, layer + '?', 100 if src in ('npc', 'equip') else pr[f'{layer}_role'] if src == 'role' else pr[layer]):
            put(layer, name, src)
    if liv and fac('emblem'):
        put('emblem', lp['emblem'], 'faction')
    else:
        opt('emblem', skip=V['emblem_grim'])
    front = P[f"back/{parts['back']}"].get('front') if 'back' in parts else None
    if front and why.get('emblem') not in ('npc', 'equip') and not banned('emblem', front.split('/', 1)[1]):
        put('emblem', front.split('/', 1)[1], why['back'])  # a pack's straps cross the chest
    opt('neck')
    opt('prop', allow_role=not kid)             # children carry no role weapons
    if age == 'elder' and 'prop' not in parts and 'prop' not in bare and not banned('prop', 'cane') and roll(s, 'cane') % 3 == 0:
        put('prop', 'cane', 'seed')
    if why.get('back') == 'npc' and why.get('prop') in ('npc', 'equip') and             not WORDS[f"back/{parts['back']}"][0] & spoken - WORDS[f"prop/{parts['prop']}"][0]:
        del parts['back'], why['back']           # "a katana" is in the hand, not also on the back
        if why.get('emblem') == 'npc' and P[f"emblem/{parts['emblem']}"].get('kind') == 'straps':
            del parts['emblem'], why['emblem']
    hidden = {h for layer in parts for h in P[f'{layer}/{parts[layer]}'].get('hides', ())} - {'body', 'head'}
    for h in hidden & set(parts):                # full plate covers the arms, power armor the legs too
        del parts[h], why[h]
    # ---- build
    build = trait('build')
    if not build:
        bw = [list(x) for x in V['build_weights'][age]]
        for x in bw:
            if x[0] in V['strong_builds'] and rset & set(V['strong_roles']):
                x[1] *= 3
            if x[0] in ('broad', 'brawny', 'stout', 'heavy', 'squat') and g == 'f':
                x[1] = max(1, x[1] // 3)
        build = pick(s, 'build', [b for b, _ in bw], [w for _, w in bw])
    # ---- colours: wardrobe -> livery -> the part's own fixed colours -> the NPC's colour words -> equipment's
    ward = pick(s, 'wardrobe', sorted(tat & amb) or sorted(amb) or sorted(tat) or V['ambience'])
    tops, bottoms, accents = V['wardrobes'][ward]
    skin = V['skin'] + (V['skin_occult'] if 'occult' in amb else [])
    if age == 'elder' and roll(s, 'grey') % 100 < 85:
        hair = pick(s, 'hairc', V['hair_old'])
    elif chance(s, 'fancy?', V['fancy_pct'][ward]):
        hair = pick(s, 'hairc', V['hair_fancy'])
    else:
        hair = pick(s, 'hairc', V['hair_natural'])
    pal = {'s': pick(s, 'skin', skin), 'h': hair, 'e': pick(s, 'eye', V['eye_glow'] if parts['eyes'] == 'glow' else V['eye']),
           't': pick(s, 'top', tops), 'u': pick(s, 'second', V['second']), 'b': pick(s, 'bottom', bottoms), 'o': pick(s, 'boots', V['boots']),
           'a': pick(s, 'accent', accents), 'm': pick(s, 'metal', V['metal']), 'c': pick(s, 'hatc', bottoms + tops[:4]),
           'k': pick(s, 'cape', tops), 'p': pick(s, 'prop', V['prop']), 'y': pick(s, 'tie', accents),
           'n': pick(s, 'neon', accents if ward == 'neon' else V['neon']), 'q': pick(s, 'mask', V['mask']),
           'l': pick(s, 'flower', V['flower']), 'w': pick(s, 'wood', V['wood'])}
    pal['g'] = pal['a']
    if liv:
        pal.update(liv['pal'] if uniform else {k: liv['pal'][k] for k in ('g',)})
    pal.update(tp.get('pal', {}))
    if tp.get('onepiece'):
        pal['b'] = pal['t']
    elif 'lower' in parts:
        pal.update(P[f"lower/{parts['lower']}"].get('pal', {}))
    for tags in (N, EQ):
        own, loose = {}, []
        for c, sl in colours(tags):
            if sl or c in V['hair_colors']:
                own.setdefault(sl or 'h', hexof(c, sl or 'h'))
            else:
                loose.append(c)
        for c in loose:                             # a colour with no noun: the top, then the accent
            sl = 't' if 't' not in own else 'a' if 'a' not in own else None
            if sl:
                own[sl] = hexof(c, sl)
        if 't' in own and tp.get('onepiece'):
            own.setdefault('b', own['t'])
        pal.update(own)
    spec = {'world_key': world_key, 'npc_id': npc_id, 'faction_id': faction_id, 'seed': s,
            'words': {'npc': N, 'no': NO, 'role': R, 'world': Wd, 'faction': liv['words'] if liv else [], 'equip': EQ},
            'amb': sorted(amb), 'age': age, 'g': g, 'build': build, 'parts': parts, 'why': why, 'pal': pal}
    # the same character for the 32-px rig, kept apart: its coarse build must not replace the kit's own
    spec['rig32'] = _rig32(spec)
    return spec


# ------------------------------------------------------------------------------------------------ 32-px rig bridge
RIG32_HATS = {'fedora', 'beanie', 'hood', 'helmet', 'conical', 'cap', 'tophat', 'crown', 'headband', 'bandana', 'witch', 'cowl'}
RIG32_BUILD = {'slim': 'slim', 'small': 'slim', 'petite': 'slim', 'broad': 'broad', 'stout': 'broad', 'brawny': 'broad', 'heavy': 'broad',
               'squat': 'broad', 'child': 'child', 'elder': 'elder'}
PROP32 = {   # rig.py pose for a prop family: (arms, [items])
    'spear': (('down', 'low_out'), [dict(kind='spear', hand='R')]),
    'staff': (('down', 'low_out'), [dict(kind='staff', hand='R')]),
    'cane': (('down', 'low_out'), [dict(kind='cane', hand='R')]),
    'blade': (('down', 'low_out'), [dict(kind='blade', hand='R', angle=-90)]),
    'jian': (('down', 'low_out'), [dict(kind='jian', hand='R', angle=-90)]),
    'knife': (('down', 'low_out'), [dict(kind='knife', hand='R', angle=-70)]),
    'club': (('down', 'low_out'), [dict(kind='club', hand='R', angle=-80)]),
    'lantern': (('out', 'down'), [dict(kind='lantern', hand='L')]),
    'book': (('chest', 'down'), [dict(kind='book', hand='L')]),
}


def _rig32(sp):
    """The same character as rig.py spec keys (the title rig knows a subset of the kit; each part names its nearest).
    rig.py is the title-screen rig (64x64 since 2026-11-19, same Rig(spec) API); render32() returns whatever size it draws."""
    P, parts, pal = AT['parts'], sp['parts'], sp['pal']
    r32 = lambda layer: P[f'{layer}/{parts[layer]}'].get('r32') if parts.get(layer) else None
    d = dict(npc=True, skin=pal['s'], hair=pal['h'], eye=pal['e'], top=pal['t'], bottom=pal['b'], boots=pal['o'],
             accent=pal['a'], metal=pal['m'], hat_color=pal['c'], shirt=pal['u'], tie=pal['y'], neon=pal['n'],
             apron=pal['p'], hair_style=r32('hair') or 'short', top_style=r32('torso') or 'tee')
    if r32('headwear') in RIG32_HATS:
        d['hat'] = r32('headwear')
        if d['hat'] == 'hood':
            d['hair_style'] = 'hood'
    d['build'] = RIG32_BUILD.get(sp['build'], sp['build'])
    if r32('facial'):
        d['beard'] = r32('facial')
    fw = r32('facewear')
    if fw in ('round', 'shades', 'eyepatch'):
        d['glasses'] = fw
    elif fw == 'mask':
        d['mask'] = pal['q']
    if r32('mark') == 'scar':
        d['scar'] = True
    if r32('back') == 'cape':
        d['cape'] = pal['k']
    if r32('back') == 'cloak' or d['top_style'] == 'cloak' or d.get('hat') == 'hood':
        d['cloak'] = pal['k']
    if parts.get('sleeves') in ('sleeve_alt', 'rolled'):
        d['sleeve'] = pal['u']
    if parts.get('sleeves') in ('bare', 'bracers', 'bandaged', 'tattooed'):
        d['bare_arms'] = True
    if parts.get('sleeves') == 'gauntlets':
        d['gauntlet'] = True
    arms, items = PROP32.get(r32('prop'), (('down', 'down'), []))
    items = [dict(it) for it in items]
    if r32('back') == 'pack':
        items = [dict(kind='pack', behind=True, color=pal['p'])] + items + [dict(kind='straps', color=pal['p'])]
    d['pose'] = dict(arms=arms, items=items, expr={'happy': 'happy', 'closed': 'closed'}.get(parts['eyes'], 'neutral'))
    return d


def render_small(spec):
    return RS.compose(spec, AT)


# ------------------------------------------------------------------------------------------------ atlas file
# npc/atlas.json (format npc-atlas/3): the normalized kit. Every row field of a part (rows, rows_f, rows_m, rows_back*,
# rows_locks*) is an image node {"rows": [96 strings]} so pack_art packs each one as {"px": [offset, 64, 96]}.
def write_atlas(path):
    doc = dict(AT)
    doc['parts'] = {k: {f: ({'rows': v} if f.startswith('rows') else v) for f, v in p.items()} for k, p in AT['parts'].items()}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(doc, fh, separators=(',', ':'), sort_keys=True, ensure_ascii=False)


def load_atlas(path):
    at = json.load(open(path, encoding='utf-8'))
    for p in at['parts'].values():
        for f in [f for f in p if f.startswith('rows')]:
            p[f] = p[f]['rows']
    return at


def render32(spec):
    from rig import Rig
    r32 = spec['rig32']
    return Rig(r32).draw(dict(r32['pose'])).px


# ================================================================================================ the save -> words
def read_save(root):
    """Word lists out of a real campaign folder (read-only): world look, 20 factions, the NPC cards.
    This adapter is preview-side; the contract with the app is only the word lists it produces."""
    rd = lambda f: open(os.path.join(root, f), encoding='utf-8').read()
    stamp = re.compile(r'\s*\[T\d+\]')
    world = ' '.join(m.group(1) for m in re.finditer(r'^\| (?:genre|setting) \| (.*?) \|$', rd('CAMPAIGN.md'), re.M))
    facs = {}
    for line in rd('FACTIONS.md').splitlines():
        c = [x.strip() for x in line.strip().strip('|').split('|')]
        if len(c) >= 6 and re.fullmatch(r'[a-z]+:[a-z0-9-]+', c[0]):
            facs[c[0]] = {'name': c[1], 'words': f'{c[1]}; {c[2]}; {c[5]}'}
    txt = rd('NPCS.md')
    looks = {}                               # "Appearance:" prose sits under a "## <First name>: ..." heading
    for m in re.finditer(r'^Appearance: (.*)$', txt, re.M):
        head = re.findall(r'^## (\w+)', txt[:m.start()], re.M)[-1]
        looks.setdefault(head, []).append(stamp.sub('', m.group(1)))
    npcs = []
    for m in re.finditer(r'^## (npc:[a-z0-9-]+).*?\n(.*?)(?=^## |\Z)', txt, re.M | re.S):
        body = m.group(2)
        f = [stamp.sub('', x).strip() for x in re.search(r'^\| identity \| (.*?) \|$', body, re.M).group(1).split(';')]
        fid, role = None, []
        for x in f[2:]:
            head = x.split()[0] if x else ''
            if ':' not in head:
                role.append(x)
            elif fid is None:                # "guild:afterlight", or "house:merrow scholarship" -> clan:merrow
                fid = head if head in facs else next((k for k in facs if k.split(':')[1] == head.split(':')[1]), None)
        she = len(re.findall(r'\b(?:she|her|hers|herself)\b', body, re.I))
        he = len(re.findall(r'\b(?:he|him|his|himself)\b', body, re.I))
        age = int(re.search(r'age (\d+)', f[1]).group(1))
        look = looks.get(f[0].split()[0], [])
        extra = (['woman'] if she > he else ['man'] if he > she else []) + (['elderly'] if age >= 60 else ['child'] if age <= 12 else [])
        npcs.append({'id': m.group(1), 'name': f[0], 'faction': fid, 'npc_words': look + extra, 'role_words': '; '.join(role)})
    return world, facs, npcs


# ================================================================================================ previews / stats
def _img(px, scale, bg=(36, 32, 48)):
    from PIL import Image
    h, w = len(px), len(px[0])
    im = Image.new('RGB', (w, h), bg)
    for y in range(h):
        for x in range(w):
            if px[y][x]:
                im.putpixel((x, y), tuple(px[y][x]))
    return im.resize((w * scale, h * scale), Image.NEAREST)


def sheet(cells, cols, scale, path, label_h=12, bg=(22, 19, 30), title=None):
    """cells = [(px, label)]"""
    block_sheet([(None, cells)], cols, scale, path, label_h, bg, title)


def block_sheet(blocks, cols, scale, path, label_h=12, bg=(22, 19, 30), title=None):
    """blocks = [(heading | None, [(px, label)])], flowed left to right; a block never straddles a line."""
    from PIL import Image, ImageDraw
    px0 = next(c[0] for _, cells in blocks for c in cells)
    h, w = len(px0), len(px0[0])
    cw, ch, hh = w * scale + 6, h * scale + label_h + 6, 13
    place, x, y = [], 0, 0                                   # (heading, cells, col, row_y)
    for heading, cells in blocks:
        for k in range(0, len(cells), cols):
            chunk = cells[k:k + cols]
            if x and x + len(chunk) > cols:
                x, y = 0, y + ch + hh
            place.append((heading if k == 0 else None, chunk, x, y))
            x += len(chunk)
            if x >= cols:
                x, y = 0, y + ch + hh
    top = 16 if title else 0
    im = Image.new('RGB', (cols * cw + 6, (y if x == 0 else y + ch + hh) + 6 + top), bg)
    d = ImageDraw.Draw(im)
    if title:
        d.text((6, 3), title, fill=(230, 220, 190))
    for heading, chunk, bx, by in place:
        if heading:
            d.text((7 + bx * cw, top + by + 5), heading[:len(chunk) * cw // 6 - 1], fill=(226, 178, 60))
        for i, (px, label) in enumerate(chunk):
            xx, yy = 6 + (bx + i) * cw, 6 + top + by + hh
            im.paste(_img(px, scale), (xx, yy))
            d.text((xx + 1, yy + h * scale + 1), label[:cw // 6], fill=(170, 170, 190))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path)


def parts_catalogue(outdir):
    base = {'g': 'x', 'build': 'average', 'parts': {'hair': 'short', 'eyes': 'open', 'mouth': 'neutral', 'torso': 'tee',
                                           'sleeves': 'sleeve', 'lower': 'pants', 'footwear': 'shoes'},
            'pal': {'s': '#f0c39b', 'h': '#5a3a28', 'e': '#3a6fd8', 't': '#3a6a8a', 'u': '#e8e2d0', 'b': '#3a3346', 'o': '#4b3328',
                    'a': '#e2b23c', 'm': '#b9c3cf', 'c': '#8a2f2f', 'k': '#6a2a4a', 'p': '#8a6a44', 'y': '#8a1d22', 'n': '#00f0ff',
                    'q': '#2a2a3a', 'g': '#f0ece0', 'l': '#ff5a7a', 'w': '#7a5236'}}
    for cat, names in AT['categories'].items():
        cells = []
        for n in names:
            if cat == 'body':
                continue
            sp = {'g': 'x', 'build': n if cat == 'build' else 'average', 'parts': dict(base['parts']), 'pal': base['pal']}
            if cat != 'build':
                sp['parts'][cat] = n
            if cat in ('eyes', 'brows', 'mouth', 'mark', 'facial', 'facewear'):
                sp['parts']['hair'] = 'slick'
            if cat in ('emblem', 'neck', 'prop'):
                sp['parts']['torso'] = 'turtleneck'
            if cat == 'lower':
                kinds = AT['parts'][f'lower/{n}'].get('fits', 'top')
                sp['parts']['torso'] = 'robe_plain' if kinds.startswith('robe') else 'dress_bodice' if kinds.startswith('dress') else 'tee'
            cells.append((RS.compose(sp, AT), n))
        if cells:
            sheet(cells, 20, 2, f'{outdir}/parts_{cat}.png', title=f'{cat}: {len(names)} parts')


def near_duplicates(world_key, world_words, n=200, thresh=640):   # 64x96: 4x the px of 32x48
    """n NPCs with no words of their own (the worst case: only the world line and the seed tell them apart).
    near-duplicate = another NPC whose silhouette differs by <= 32 px AND fewer than `thresh` shared pixels differ
    visibly in colour. -> (near-duplicates, unique silhouettes, min / median silhouette distance to the nearest other)."""
    imgs = [render_small(npc_spec(world_key, f'npc:extra-{i:03d}', world_words=world_words)) for i in range(n)]
    flat = [[p for row in im for p in row] for im in imgs]
    mask = [sum(1 << k for k, p in enumerate(f) if p is not None) for f in flat]
    dup, nearest = 0, []
    for i in range(n):
        best, isdup = 999, False
        for j in range(n):
            if j == i:
                continue
            x = bin(mask[i] ^ mask[j]).count('1')
            best = min(best, x)
            if x <= 128:  # same silhouette: is the colouring also close?
                diff = sum(1 for a, b in zip(flat[i], flat[j]) if a and b and sum(abs(a[k] - b[k]) for k in range(3)) > 48)
                isdup = isdup or diff < thresh
        nearest.append(best)
        dup += isdup
    nearest.sort()
    return dup, len(set(mask)), nearest[0], nearest[n // 2]


FIRST = ('Ada Bram Cato Dara Edda Finn Gale Hale Ines Joss Kira Lome Mave Nils Orla Pell Quin Rook Sena Tove Ulla Vane Wren Yara').split()
ROLE8 = ['guard', 'merchant', 'priest', 'healer', 'smith', 'scholar', 'hunter', 'performer']
WORLDS = [   # invented worlds: nothing but this one line each, plus faction NAMES
    ('jade_terraces', 'jade terraces, silk robes, sword sects',
     ['Azure Crane Sect', 'Iron Lotus Hall', 'Crimson Moon Cult', 'White Tiger Escort', 'Golden Carp Guild', 'Black Tortoise Fort',
      'Emerald Bamboo Villa', 'Silver Snow Palace', 'Red Lantern House', 'Thunder Fist School']),
    ('neon_rain', 'neon rain, chrome implants, megacorp towers',
     ['Chrome Saints', 'Neon Jackals', 'MetroSec Security', 'Helix Biotech Lab', 'Red Circuit', 'Zero Day Crew',
      'Orbital Customs Authority', 'Lotus Syndicate', 'Rust Angels', 'Skyline Medics']),
    ('frost_fjords', 'frost fjords, furs, longships',
     ['Wolf Clan', 'Raven Banner', 'Iron Axe Hird', 'White Bear Lodge', 'Sea Serpent Crew', 'Thunder Hammer Smiths', 'Frost Oak Hall',
      'Red Shield Guard', 'Gold Ring Traders', 'Black Longship Raiders']),
]


def _slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def _liv_label(sp):
    p = sp['parts']
    return f"{p['torso']} / {p['emblem']}" + (f" / {p['headwear']}" if sp['why'].get('headwear') == 'faction' else '')


def cast_sheet(path):
    """The real save: every NPC card, grouped by faction, plus anonymous members so each livery shows on four people."""
    world, facs, npcs = read_save(SAVE)
    key, blocks, specs = 'the-hundredth-wish', [], []
    for fid, f in list(facs.items()) + [(None, {'name': 'unaffiliated', 'words': ''})]:
        mem = [n for n in npcs if n['faction'] == fid]
        cells = []
        for n in mem:
            sp = npc_spec(key, n['id'], n['npc_words'], fid, f['words'], world, n['role_words'])
            specs.append((n, sp))
            cells.append((render_small(sp), n['name'].split()[0] + ('*' if len(n['npc_words']) > 1 else '')))
        for i in range(max(0, 4 - len(mem)) if fid else 0):
            cells.append((render_small(npc_spec(key, f'{fid}#member-{i}', (), fid, f['words'], world)), '(member)'))
        sp = npc_spec(key, f'{fid}#member-0', (), fid, f['words'], world) if fid else None
        blocks.append((f"{f['name']}: {_liv_label(sp)}" if fid else 'unaffiliated (own words, role words, world, seed)', cells))
    block_sheet(blocks, 12, 2, path, title=f'the-hundredth-wish: {len(npcs)} NPC cards + {len(facs)} factions from the save; '
                                            f'world words {sorted(set(tokenize(world, world=True)))}')
    return world, facs, npcs, specs


def world_sheet(key, look, factions, path):
    cells = []
    for i, nm in enumerate(FIRST):
        role = ROLE8[i - 16] if i >= 16 else ''
        cells.append((render_small(npc_spec(key, f'npc:{_slug(nm)}', (), world_words=look, role_words=role)), role or nm))
    blocks = [('16 NPCs with no words of their own, then 8 with a one-word role', cells)]
    for f in factions:
        mem = [npc_spec(key, f'faction:{_slug(f)}#member-{i}', (), f'faction:{_slug(f)}', f, look) for i in range(4)]
        blocks.append((f'{f}: {_liv_label(mem[0])}', [(render_small(sp), '') for sp in mem]))
    block_sheet(blocks, 12, 2, path, title=f'"{look}"  ->  world tags {sorted(set(tokenize(look, world=True)))}')


CAST48 = [   # (heading, world words, genre lens): 12 campaigns x 4 people (she, he, she, he), role words vary
    ('wuxia (world words)', 'jade terraces, silk robes, sword sects, wuxia', None),
    ('fantasy (lens)', 'a kingdom of keeps and taverns', 'fantasy'),
    ('north (world words)', 'frost fjords, furs, longships', None),
    ('pirate seas', 'harbor towns, pirate ships, islands', 'adventure'),
    ('desert', 'dunes, oasis bazaars, caravans', None),
    ('western', 'dusty prairie saloons, outlaws', None),
    ('victorian manor', 'gaslight ballrooms, regency estates', 'romance'),
    ('noir (lens)', 'rain-slick city, jazz clubs', 'detective-fiction'),
    ('mafia (lens)', 'the family business', 'mafia'),
    ('cyberpunk', 'neon rain, chrome implants, megacorp towers', None),
    ('science-fiction (lens)', 'orbital station', 'science-fiction'),
    ('slice-of-life (lens)', 'a seaside town high school', 'slice-of-life'),
]
ROLES48 = ['guard', 'merchant', 'priest', 'noble', 'healer', 'thug', 'scholar', 'performer', 'smith', 'hunter', 'servant', 'official']


def contact48(path, scale=2):
    """48 people: 12 campaigns (world words / genre lens) x she, he, she, he; the genre fence keeps each campaign's
    wardrobe its own. Labels: who and the role; red label = a part outside the campaign's ambiences (must not happen)."""
    blocks, bad = [], 0
    for k, (head, ww, lens) in enumerate(CAST48):
        cells = []
        for i in range(4):
            g = 'she/her' if i % 2 == 0 else 'he/him'
            role = ROLES48[(k + i * 5) % len(ROLES48)] if i else ''
            sp = npc_spec(f'cast48-{k}', f'npc:{i}', [f'pronouns: {g}'], world_words=ww, role_words=role, lens=lens)
            amb = set(sp['amb'])
            out = [l for l, n in sp['parts'].items() if amb and WORDS[f'{l}/{n}'][2] and not WORDS[f'{l}/{n}'][2] & amb]
            bad += bool(out)
            cells.append((render_small(sp), f"{g[:2]} {role or sp['build']}" + (' !' + ','.join(out) if out else '')))
        blocks.append((f"{head}: {','.join(sorted(sp['amb']))}", cells))
    block_sheet(blocks, 8, scale, path, title='48 people across 12 campaigns: genre fence + female / male bodies')
    return bad


def _sha(spec):
    raw = bytes(c for row in render_small(spec) for p in row for c in (p or (0, 0, 0)) + ((255,) if p else (0,)))
    return hashlib.sha256(raw).hexdigest()


VECTORS = [   # (note, world_key, npc_id, npc_words, faction_id, faction_words, world_words, role_words)
    ('no words at all: the seed decides', 'w1', 'npc:blank', '', None, '', '', ''),
    ('no words, another id', 'w1', 'npc:blank-2', '', None, '', '', ''),
    ('world words only', 'neon_rain', 'npc:vex', '', None, '', 'neon rain, chrome implants, megacorp towers', ''),
    ('world words only', 'frost_fjords', 'npc:tove', '', None, '', 'frost fjords, furs, longships', ''),
    ('npc look prose, colours bound to nouns', 'the-hundredth-wish', 'npc:nella-saye',
     'chestnut hair cut just below her chin, brown eyes, an olive coat over ordinary work clothes and scuffed boots', None, '',
     'modern world, towers, clans, guilds, businesses', 'Genius artifactor'),
    ('npc words beat a clashing world', 'neon_rain', 'npc:old-farmer', 'straw hat, grey beard, sandals', None, '',
     'neon rain, chrome implants, megacorp towers', 'farmer'),
    ('role words only', 'jade_terraces', 'npc:guard-1', '', None, '', 'jade terraces, silk robes, sword sects', 'gate guard'),
    ('synonyms: spectacles necktie cloak blade', 'w2', 'npc:syn', 'spectacles, a necktie, a hooded cloak and a blade', None, '', '', ''),
    ('plurals: robes boots braids torches gloves', 'w2', 'npc:plural', 'red robes, tall boots, braids, torches, gloves', None, '', '', ''),
    ('accents and case: ÉPÉE cRÂne Señora, BLÜE Röbe', 'w2', 'npc:fold', 'ÉPÉE cRÂne Señora, BLÜE Röbe, Tätowiert tattoos', None, '', '', ''),
    ('faction from its name only: colour + emblem words', 'jade_terraces', 'npc:mei', '', 'faction:azure-crane-sect', 'Azure Crane Sect',
     'jade terraces, silk robes, sword sects', 'disciple'),
    ('same faction, second member', 'jade_terraces', 'npc:bo', '', 'faction:azure-crane-sect', 'Azure Crane Sect',
     'jade terraces, silk robes, sword sects', ''),
    ('faction with no words: the faction seed decides', 'w1', 'npc:member', '', 'faction:nameless', '', '', ''),
    ('faction prose from a save', 'the-hundredth-wish', 'npc:rafael-dain', 'man', 'union:coil',
     'Coil Workers Union; major labor organization; Grid maintenance, training, injury support',
     'modern world, towers, clans, guilds, businesses', 'Mana engineer; C control'),
    ('npc words beat the livery', 'the-hundredth-wish', 'npc:odd-one', 'a red scarf, an eyepatch and a long black coat', 'union:coil',
     'Coil Workers Union; major labor organization; Grid maintenance, training, injury support',
     'modern world, towers, clans, guilds, businesses', ''),
    ('explicit faction colours and emblem', 'w3', 'npc:herald', 'woman', 'faction:dawn', 'crimson and gold tabards, a silver sun emblem', 'castle, knights', 'herald'),
    ('person words: elder, build', 'frost_fjords', 'npc:grandmother', 'an elderly, stout woman with a white braid and a fur cloak', None, '',
     'frost fjords, furs, longships', ''),
    ('child: no role weapon', 'w3', 'npc:squire', 'a child', None, '', 'castle, knights', 'guard'),
    ('phrases: a long coat is a coat (not long hair), a hard hat is one hat', 'w2', 'npc:phrase', 'a long black coat, a hard hat, a bow tie', None, '', '', ''),
    ('negation: bare-headed, clean-shaven, no scarf - against role words and a livery with a hard hat', 'the-hundredth-wish', 'npc:bare',
     'bare-headed and clean-shaven, without a scarf', 'union:coil', 'Coil Workers Union; major labor organization; Grid maintenance, training, injury support',
     'modern world, towers, clans, guilds, businesses', 'old dockhand'),
    ('negation scope: one unknown word may stand between, colours go with it', 'w2', 'npc:neg', 'no visible scar, without her usual red hat, a blue scarf', None, '', '', ''),
    ('ambience: modern words outweigh a bare "fantasy"', 'the-hundredth-wish', 'npc:trader', '', None, '',
     'Modern-world reincarnation; tower progression fantasy. Trams, clans, guilds, businesses', 'merchant'),
    ('ambience: "fantasy" alone is still a castle world', 'w4', 'npc:trader', '', None, '', 'tower progression fantasy', 'merchant'),
    ('emblem by what the faction is: a council gets a civic one', 'the-hundredth-wish', 'npc:clerk', '', 'civic:larkspur',
     'Larkspur City Council; major civic institution; local government; Housing, transport, schools, seawalls',
     'Modern-world reincarnation; tower progression fantasy. Trams, clans, guilds, businesses', 'clerk'),
    ('role words alone, beside trams: mercenaries wear a uniform, not a tabard', 'the-hundredth-wish', 'npc:merc', 'man', 'guild:glasshouse',
     'Glasshouse; major guild; Mercenary clears and private security; famous equipment budget',
     'Modern-world reincarnation; tower progression fantasy. Trams, clans, guilds, businesses', 'B tank'),
    ('negation over a list: or / and carry it on, also past a comma', 'w2', 'npc:neglist',
     ['no hat or cloak, without scarf and gloves', 'no beard, moustache or scar; a red coat'], None, '', '', 'guard'),
    ("owners: a fighter's build is a body, not a job; a hair tie is no necktie; long legs are not long hair", 'the-hundredth-wish', '@protagonist',
     ["Rian has long black hair, usually caught in a loose tie at the nape. He stands 176 cm tall with a lean, fully conditioned "
      "nineteen-year-old fighter\u2019s build, long legs and his mother's amber-brown eyes.", 'man'], None, '',
     'Modern-world reincarnation; tower progression fantasy. Trams, clans, guilds, businesses', ''),
    ('build words: tall is a build, tall boots and a heavy coat are not', 'w2', 'npc:tall', 'a tall woman in tall boots and a heavy grey coat', None, '', '', ''),
    ('builds: stout; short hair by a hair word after it', 'w2', 'npc:stout', 'a stout old man, short grey hair, a short temper', None, '', '', "the baker's apprentice"),
    ('builds: brawny and petite side by side (same words otherwise)', 'w2', 'npc:brawny', 'a brawny smith in a leather apron', None, '', '', ''),
    ('builds: petite', 'w2', 'npc:petite', 'a petite smith in a leather apron', None, '', '', ''),
    ('gender: a card that only says she/her is a woman, no beard; the pronouns line is never drawn', 'w2', 'npc:she',
     ['tall, thin, a grey wool robe with gold filaments', 'pronouns: she/her'], None, '', '', ''),
    ('gender: pronouns he/him and a grey beard: the beard is his own words', 'w2', 'npc:he',
     ['grey beard, a leather apron', 'pronouns: he/him'], None, '', '', ''),
    ('gender: an identity line with her pronouns (no look words name it)', 'w2', 'npc:widow',
     ['sharp suit, silver hair, gold cufflinks', 'identity: Varga, 50, head of Omnitech; she buried her husband'], None, '', '', ''),
    ('gender: they/them is unknown: no gendered part, no facial hair', 'w2', 'npc:they',
     ['hooded cloak, data-glyph necklace', 'pronouns: they/them'], None, '', '', ''),
    ('gender: a bearded woman: her own words ask for the beard', 'w2', 'npc:bearded', 'a bearded woman in a red dress', None, '', '', ''),
    # ---- HD art 2 (kit64): two bodies, the genre fence, the genre lens, equipment
    ('body: female (pronouns she/her): the female base body and drawings', 'w5', 'npc:body-f', ['a plain tunic', 'pronouns: she/her'],
     None, '', '', ''),
    ('body: male (pronouns he/him): the male base body and drawings', 'w5', 'npc:body-m', ['a plain tunic', 'pronouns: he/him'],
     None, '', '', ''),
    ('body: unknown (no pronouns, no gendered words): the male body, no gendered part, no beard', 'w5', 'npc:body-x', 'a plain tunic',
     None, '', '', ''),
    ('genre fence: a wuxia world never hands out a neon part (role and seed)', 'jade_terraces', 'npc:fence', '', None, '', 'jade terraces, silk robes, sword sects, wuxia',
     'guard', None, None),
    ('genre fence: her own words may still ask for one', 'jade_terraces', 'npc:fence-own', ['a chrome cyber jacket', 'pronouns: she/her'],
     None, '', 'jade terraces, silk robes, sword sects, wuxia', '', None, None),
    ('genre lens: science-fiction -> scifi + neon, no world words', 'starfall', 'npc:lens-sf', 'pronouns: he/him', None, '', '', 'pilot',
     'science-fiction', None),
    ('genre lens: slice-of-life -> modern + school', 'town', 'npc:lens-sol', 'pronouns: she/her', None, '', '', 'student',
     'slice-of-life', None),
    ('genre lens: a value that is no lens is read as world words (jianghu -> silk)', 'w6', 'npc:lens-w', '', None, '', '', '', 'jianghu', None),
    ('equipment: armor over a dress, a jian in hand (the hero)', 'jade_terraces', '@protagonist',
     ['a woman in a red qipao', 'pronouns: she/her'], None, '', 'jade terraces, silk robes, sword sects, wuxia', '', None,
     {'main-hand': 'steel jian', 'off-hand': '', 'body': 'red silk qipao', 'armor': 'lamellar armor', 'head': '', 'accessory': ''}),
    ('equipment: empty hands, armor and head slots: nothing seeded there', 'w7', '@protagonist', 'a grey coat', None, '', 'castle, knights',
     'guard', None, {'main-hand': '', 'off-hand': '', 'body': 'grey wool coat', 'armor': '', 'head': '', 'accessory': ''}),
    ('equipment: modern kevlar vest and pistol, cap', 'precinct', '@protagonist', ['pronouns: he/him'], None, '', 'city precinct, squad cars',
     '', 'police-procedural', {'main-hand': 'pistol', 'body': 'jeans and a hoodie', 'armor': 'kevlar vest', 'head': 'baseball cap'}),
]


def vectors():
    out = []
    for case in VECTORS:
        note, wk, nid, nw, fid, fw, ww, rw, lens, eq = tuple(case) + (None, None)[len(case) - 8:]
        sp = npc_spec(wk, nid, nw, fid, fw, ww, rw, lens, eq)
        assert sp == npc_spec(wk, nid, nw, fid, fw, ww, rw, lens, eq)
        v = {'note': note, 'in': {'world_key': wk, 'npc_id': nid, 'npc_words': nw, 'faction_id': fid, 'faction_words': fw,
                                  'world_words': ww, 'role_words': rw, 'lens': lens, 'equip': eq},
             'seed': sp['seed'], 'tags': sp['words'], 'amb': sp['amb'], 'age': sp['age'], 'g': sp['g'], 'build': sp['build'],
             'parts': sp['parts'], 'why': sp['why'], 'pal': sp['pal'], 'rgba_sha256': _sha(sp)}
        if fid:
            v['faction_seed'] = fnv1a32(f'{wk}|{fid}'.encode())
        out.append(v)
    return out


def demo():
    """Self-check: the tokenizer contract and the priority order. Fails loudly if either breaks."""
    assert fnv1a32(b'') == 0x811C9DC5 and fnv1a32(b'a') == 0xE40C292C
    assert tokenize('Chestnut hair, cut just below her chin; brown EYES') == ['chestnut', 'hair', 'chin', 'bob', 'brown', 'eyes']
    assert tokenize('robes boots torches cloaks furs glasses') == ['robe', 'boots', 'torch', 'cloak', 'fur', 'glasses']   # plurals
    assert tokenize('spectacles and a necktie') == ['spectacles', 'glasses', 'necktie', 'tie'] and tokenize(['Röbe', 'ÉPÉE', 'Señora']) == ['robe', 'epee']   # syn, fold
    assert words('Señora ÉPÉE, tall-boots x 12') == ['senora', 'epee', 'tall', 'boots']
    assert LV.LIVERY == V['livery'] and LV.ACCENT == V['livery_accent']                  # one hue list for people and halls
    assert tokenize('an ox, of it; the old THE') == [] and tokenize('') == []
    assert colours(tokenize('red and gold robes, a silver crane, olive')) == [('red', 't'), ('gold', 'a'), ('silver', None), ('olive', None)]
    P = AT['parts']
    neon = 'neon rain, chrome implants, megacorp towers'
    a = npc_spec('w', 'npc:a', 'an eyepatch and an olive coat', world_words=neon)
    assert a['parts']['facewear'] == 'eyepatch' and 'coat' in P[f"torso/{a['parts']['torso']}"]['tags'] and a['pal']['t'] == V['colors']['olive']
    b = npc_spec('w', 'npc:b', 'straw hat', world_words=neon)                       # asked for: worn although the world clashes
    assert 'straw' in P[f"headwear/{b['parts']['headwear']}"]['tags']
    straw = sum('straw' in P[f"headwear/{sp['parts'].get('headwear')}"]['tags'] for sp in
                (npc_spec('w', f'npc:{i}', world_words=neon) for i in range(300)) if sp['parts'].get('headwear'))
    assert straw == 0, straw                                                         # not asked for: the genre fence
    m1 = npc_spec('w', 'npc:m1', '', 'f:x', 'crimson tabards, gold star emblem')
    m2 = npc_spec('w', 'npc:m2', 'a blue hood', 'f:x', 'crimson tabards, gold star emblem')
    assert m1['parts']['torso'] == m2['parts']['torso'] and 'tabard' in P[f"torso/{m1['parts']['torso']}"]['tags']
    assert 'star' in WORDS[f"emblem/{m1['parts']['emblem']}"][0] and m1['pal']['t'] == LV.LIVERY[0] and m1['pal']['g'] == LV.ACCENT[1]
    assert [m1['pal'][k] for k in 'tug'] == list(LV.colours(LV.faction_seed('w', 'f:x'), words('crimson tabards, gold star emblem')).values())
    assert 'hood' in WORDS[f"headwear/{m2['parts']['headwear']}"][0] and m2['pal']['c'] == V['colors']['blue']
    assert npc_spec('w', 'npc:n') == npc_spec('w', 'npc:n') and npc_spec('w', 'npc:n')['parts'] != npc_spec('w2', 'npc:n')['parts']
    # ---- phrases, negation, ambience, emblems (wordread + the tables in vocab.json)
    assert words('The long coat, without a hat') == ['long', 'coat', 'hat'] == WR.tokenize('The long coat, without a hat')
    assert read('a long coat and a hard hat') == (['trenchcoat', 'coat', 'hardhat'], [])
    assert read('bare-headed, no red scarf, a hat; clean-shaven') == ([], ['hat', 'scarf', 'beard', 'moustache'])
    # a person's own words: lists after a negator, owners, bound "long / short", loose build words
    own = lambda t: read(t, own=True)
    assert own('no hat or cloak, a scarf') == (['scarf'], ['hat', 'cloak']) and own('without hat and scarf')[1] == ['hat', 'scarf']
    assert own("a lean fighter's build, his mother's eyes, a wizard's hat")[0] == ['slim', 'eyes', 'hat']
    assert own('long black hair; long legs, a short temper; hair cut short')[0] == ['long', 'black', 'hair', 'hair', 'short']
    assert own('a heavy coat, tall boots, a tall man, stout')[0] == ['coat', 'boots', 'tall', 'male', 'stout']
    hero = npc_spec('w', '@protagonist', "long black hair in a loose tie at the nape. A lean nineteen-year-old fighter's build.")
    assert hero['build'] == 'slim' and 'guard' not in hero['words']['npc'] and not {'headwear', 'prop', 'neck'} & set(hero['parts']) - \
        {k for k, v in hero['why'].items() if v == 'seed'}, hero
    assert npc_spec('w', 'npc:t', 'a tall woman')['build'] == 'tall' and npc_spec('w', 'npc:t', 'tall boots')['words']['npc'] == ['boots']
    assert colours(tokenize('a long black coat')) == [('black', 't')] == colours(tokenize('a black long coat'))
    c = npc_spec('w', 'npc:c', 'a black long coat, no hat', 'f:x', 'crimson tabards, gold star emblem, steel helmets')
    assert 'headwear' not in c['parts'] and 'coat' in P[f"torso/{c['parts']['torso']}"]['tags'] and c['pal']['t'] == V['colors']['black']
    assert npc_spec('w', 'npc:c2', '', 'f:x', 'crimson tabards, gold star emblem, steel helmets')['parts']['headwear']
    mixed = 'Modern-world reincarnation; tower progression fantasy. Trams, clans, guilds, businesses'
    assert 'castle' not in tokenize(mixed, world=True) and 'castle' in tokenize(mixed) and tokenize('epic fantasy', world=True) == ['castle']
    clash = 0                                                            # a bare "fantasy" beside trams: no helmets, no turbans
    for i in range(300):
        sp = npc_spec('w', f'npc:m{i}', world_words=mixed, role_words=('merchant', 'guard', 'assassin')[i % 3])
        hat = sp['parts'].get('headwear')
        if hat and WORDS[f'headwear/{hat}'][2] and 'modern' not in WORDS[f'headwear/{hat}'][2]:
            assert sp['why']['headwear'] == 'seed', (i, hat)            # never because of the role ...
            clash += 1
    assert clash == 0, clash                                             # ... nor by the seed: the genre fence
    for i in range(200):                                                 # what a faction IS picks its emblem; grim ones are asked for
        assert livery('w', f'f:{i}', 'City Council; local government', mixed)['parts']['emblem'] in V['emblem_for']['official']
        assert livery('w', f'f:{i}', 'The Quiet Hands', mixed)['parts']['emblem'] not in V['emblem_grim']
    assert livery('w', 'f:s', 'Prison Guild; shackles', 'castle, dungeon')['parts']['emblem'] == 'shackles'   # grim, but named
    # ---- who the person is: never a coin flip, never a seeded beard
    for i in range(500):
        sp = npc_spec('w', f'npc:u{i}')
        assert sp['g'] == 'x' and 'facial' not in sp['parts'] and not any(P[f'{l}/{n}'].get('g') for l, n in sp['parts'].items()), (i, sp['parts'])
        sp = npc_spec('w', f'npc:u{i}', ['a red coat', 'pronouns: she/her'])
        assert sp['g'] == 'f' and 'facial' not in sp['parts'] and sp['words']['npc'] == ['red', 'coat'], (i, sp['parts'])
        assert 'facial' not in npc_spec('w', f'npc:u{i}', 'an old man', role_words='wizard')['parts']
    assert npc_spec('w', 'npc:he', ['grey beard', 'pronouns: he/him'])['parts']['facial']
    assert npc_spec('w', 'npc:q', 'the queen')['g'] == 'f' and 'noble' in npc_spec('w', 'npc:q', 'the queen')['words']['npc']
    assert npc_spec('w', 'npc:b', 'a bearded woman')['g'] == 'f' and npc_spec('w', 'npc:b', 'a bearded woman')['parts']['facial']
    assert npc_spec('w', 'npc:t', ['her coat', 'pronouns: they/them'])['g'] == 'x'          # the line beats the words
    assert npc_spec('w', 'npc:t', ['a coat', 'identity: Ann, his sister'])['g'] == 'x'       # one each: unknown
    merc = livery('w', 'f:g', 'Mercenary clears and private security', mixed)['parts']
    assert 'modern' in WORDS[f"torso/{merc['torso']}"][2] and 'tabard' in livery('w', 'f:g', 'Mercenary tabards', 'castle')['parts']['torso']
    # ---- HD art 2: two bodies. f -> the female drawings, m and x -> the male ones; x never gets a gendered part
    tun = 'a plain tunic'
    f, m, x = (npc_spec('w', 'npc:b', [tun, f'pronouns: {p}']) for p in ('she/her', 'he/him', 'they/them'))
    assert (f['g'], m['g'], x['g']) == ('f', 'm', 'x') and f['parts']['torso'] == m['parts']['torso'] == x['parts']['torso']
    assert render_small(dict(x, g='m')) == render_small(x) != render_small(dict(x, g='f'))
    for i in range(300):
        sp = npc_spec('w', f'npc:g{i}', 'a person', world_words=mixed, role_words=('guard', 'noble', 'priest')[i % 3])
        assert sp['g'] == 'x' and not any(P[f'{l}/{n}'].get('g') for l, n in sp['parts'].items()) and 'facial' not in sp['parts']
        sp = npc_spec('w', f'npc:g{i}', ['a person', 'pronouns: she/her'], world_words=mixed)
        assert all(P[f'{l}/{n}'].get('g') in ('', None, 'f') for l, n in sp['parts'].items()), sp['parts']
        sp = npc_spec('w', f'npc:g{i}', ['a person', 'pronouns: he/him'], world_words=mixed)
        assert all(P[f'{l}/{n}'].get('g') in ('', None, 'm') for l, n in sp['parts'].items()), sp['parts']
    # ---- the genre fence: a wuxia campaign never shows a part at home only elsewhere, unless the person's words ask
    wux = 'jade terraces, silk robes, sword sects, wuxia'
    for i in range(400):
        sp = npc_spec('wx', f'npc:w{i}', world_words=wux, role_words=('guard', 'merchant', 'thug', 'noble', '')[i % 5],
                      faction_id=('f:a' if i % 4 == 0 else None), faction_words='Azure Crane Sect')
        assert sp['amb'] == ['silk']
        for l, n in sp['parts'].items():
            assert not WORDS[f'{l}/{n}'][2] or 'silk' in WORDS[f'{l}/{n}'][2], (i, l, n, sp['why'][l])
    own_cyber = npc_spec('wx', 'npc:c', 'a cyber jacket and a katana', world_words=wux)
    assert 'neon' in WORDS[f"torso/{own_cyber['parts']['torso']}"][2] and own_cyber['why']['torso'] == 'npc'
    # ---- the genre lens (CAMPAIGN.md genre_lens:) -> ambiences; every lens in the skill is in the table
    lenses = os.path.join(os.path.dirname(os.path.dirname(ROOT)), 'skills', 'rpg-engine', 'references', 'genre-lenses')
    if os.path.isdir(lenses):
        have = {f[:-3] for f in os.listdir(lenses) if f.endswith('.md') and f != 'README.md'}
        assert have == set(V['lens']), have ^ set(V['lens'])
    assert ambience((), 'science-fiction') == {'scifi', 'neon'} and ambience((), 'Slice of Life') == {'modern', 'school'}
    assert ambience((), 'romance') == set() and ambience((), 'wuxia') == {'silk'} and ambience('castle', 'mafia') == {'castle', 'noir', 'modern'}
    for i in range(200):
        sp = npc_spec('m', f'npc:l{i}', lens='mecha', role_words=('pilot', 'student', '')[i % 3])
        assert all(not WORDS[f'{l}/{n}'][2] or WORDS[f'{l}/{n}'][2] & {'scifi', 'neon', 'school'} for l, n in sp['parts'].items())
    # ---- equipment: the hero's equipped items are her own words for the layer their slot dresses, over the seed
    eq = {'main-hand': 'steel jian', 'off-hand': '', 'body': 'red silk qipao', 'armor': 'lamellar armor', 'head': '', 'accessory': ''}
    h = npc_spec('wx', '@protagonist', ['pronouns: she/her'], world_words=wux, equip=eq)
    assert (h['parts']['prop'], h['parts']['torso'], h['parts']['armor']) == ('jian', 'qipao', 'lamellar'), h['parts']
    assert h['parts']['lower'] == 'qipao_skirt' and {h['why'][k] for k in ('prop', 'torso', 'armor')} == {'equip'} and 'headwear' not in h['parts']
    assert h['pal']['t'] == hexof('red', 't')
    for i in range(100):                     # empty hand / armor / head slots: nothing seeded there, whatever the role
        sp = npc_spec('w', f'@p{i}', world_words='castle, knights', role_words='guard', equip={k: '' for k in
                      ('main-hand', 'off-hand', 'both-hands', 'body', 'armor', 'head', 'accessory')})
        assert not {'prop', 'armor', 'headwear'} & set(sp['parts']), sp['parts']
    k = npc_spec('w', '@k', 'a long black coat', equip={'body': 'a leather jacket', 'main-hand': 'a pistol'})
    assert 'jacket' in WORDS[f"torso/{k['parts']['torso']}"][0] and k['why']['torso'] == 'equip'      # equipment beats the look
    # ---- a back item with straps puts them on the chest
    bp = npc_spec('w', 'npc:bp', 'a big backpack')
    assert bp['parts']['back'] == 'backpack' and bp['parts']['emblem'] == 'straps_backpack'


def main():
    global AT, V
    out = f'{ROOT}/previews/npcgen'
    os.makedirs(f'{ROOT}/npc', exist_ok=True)
    write_atlas(f'{ROOT}/npc/atlas.json')
    with open(f'{ROOT}/npc/vocab.json', 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(V, fh, indent=1, ensure_ascii=False)
    AT = load_atlas(f'{ROOT}/npc/atlas.json')                          # prove the runtime needs only the two JSON files
    V = json.load(open(f'{ROOT}/npc/vocab.json', encoding='utf-8'))
    _index()
    demo()
    bad = contact48(f'{ROOT}/previews/hd4/M_cast48.png', 3)
    assert bad == 0, f'{bad} people wear a part outside their campaign'
    parts_catalogue(f'{out}/parts')
    counts = {c: len(v) for c, v in AT['categories'].items()}
    print('parts:', counts, 'total', sum(counts.values()))
    print(f"vocab: {len(V['tags'])} tags, {len(V['syn'])} synonyms, {len(V['stop'])} stop words, {len(V['colors'])} colour words")
    stats = []
    if os.path.isdir(SAVE):
        world, facs, npcs, specs = cast_sheet(f'{out}/hundredth_wish_cast.png')
        sheet([(render32(sp), n['name'].split()[0]) for n, sp in specs[:12]], 6, 6, f'{out}/hundredth_wish_32.png',
              title='the-hundredth-wish: first 12 cast members on the title rig (rig.py)')
        src = {}
        for n, sp in specs:
            for layer, w in sp['why'].items():
                src[w] = src.get(w, 0) + 1
        print(f'the-hundredth-wish: {len(npcs)} NPCs, {len(facs)} factions; layers decided by', src)
        for n, sp in specs:
            print(f"  {n['name']:15s} {str(n['faction']):18s} role={sp['words']['role']} npc={sp['words']['npc']}")
        stats.append(('the-hundredth-wish', world))
    else:
        print('save not found, skipping the cast sheet:', SAVE)
    for key, look, facs_ in WORLDS:
        world_sheet(key, look, facs_, f'{out}/world_{key}.png')
        stats.append((key, look))
    stats.append(('no_words', ''))
    for key, look in stats:
        dup, sil, mn, med = near_duplicates(key, look)
        print(f'{key:20s} 200 NPCs, no words of their own: near-duplicates={dup} unique silhouettes={sil} '
              f'silhouette distance to nearest other: min={mn}px median={med}px')
    with open(f'{ROOT}/npc/test_vectors.json', 'w', encoding='utf-8', newline=chr(10)) as fh:
        json.dump(vectors(), fh, indent=1, ensure_ascii=False)
    print(f'{len(VECTORS)} test vectors; done ->', out)


if __name__ == '__main__':
    sys.exit(main())
