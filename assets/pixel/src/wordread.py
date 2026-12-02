"""THE word reader: the single contract for turning a save's text into words, shared by the NPC kit (npcgen.py),
the room composer (rooms.py) and both app ports. Integer / ASCII logic only, no regex, no unicodedata.

Data (assets/pixel/words/):
    fold.txt      byte-for-byte copy of python/rpgtui/data/looks_fold.txt   (accent fold table)
    stop.txt      byte-for-byte copy of python/rpgtui/data/looks_stop.txt   (stop words)
    phrases.json  neg (negators), soft (bare genre words), measure (unit words), phrases (multi-word term -> the
                  words it means)

BASE (kit-independent; `toks` and `tokenize` are exactly python/rpgtui/art/looks.py's):
    1 drop combining marks U+0300..U+036F; replace each character by its fold-table entry, if it has one
    2 ASCII-lowercase A-Z
    3 every character outside [a-z0-9] ends the current token
    4 keep a token when it is a negator or a list word ("or", "nor"; "and" only right before a word that is itself
      kept and is no negator); else drop it when it is shorter than 3 or a stop word                 -> base()
MATCH (per kit, with that kit's tags / synonyms / stop list):
    5 phrases: at each position the longest phrase key (<= MAXLEN base tokens; the last token may carry a plural
      "es" / "s") is replaced by its words; a word written "-x" removes x. The kit's colour words may stand between
      a key's tokens ("long black coat"); they are put in front of the phrase's words. List words never count
      as a key's token. With `things` given, a possessive ("fighter's", curly apostrophe too) ends its string
      there: no phrase spans it, and its term is marked as an owner
    6 a plain token in the kit's stop list is skipped; every other word is looked up: exact tag, synonym, then the
      same without a trailing "es", then without a trailing "s"; unknown words are ignored
    6b owners (`things` given): an owner term keeps only its tags that are in `things` ("the hat's brim" is a
      hat; "a fighter's build", "her mother's eyes" say nothing about who this is)
    6c `bound` (tag -> head tags): the tag counts only when the term right after it (colour and stop terms
      skipped) carries one of its heads ("long black hair"), or - unless an unknown word stands right after it -
      the term right before it does ("hair cut short"; not "black hair, long legs").
      `loose` tags are dropped when the term right after them (same skipping) carries a tag in `things`
      ("heavy coat", "tall boots": the coat is heavy, not the person), and when the term right before them is a
      number or a unit word ("176 cm tall", "six feet tall": a measurement)
    7 negation: after a negator the next term that resolves is removed instead of added (all words of a phrase).
      Colour tags on the way are dropped with it; one unknown term may stand in between, a second one ends it.
      A list word right after a removal carries the negation on to the next term ("no hat or cloak", "without
      hat and scarf"); "or" / "nor" also takes the plain terms between the removal and itself ("no hat, cloak or
      scarf"). "and" does that only when nothing stands in between
    8 a removed tag is taken out wherever it stands
    9 ambience (world text only): among the tags in `amb`, those that only bare genre words (soft) gave are
      dropped when any other word names an ambience; then every ambience named less than a third as often as the
      most named one is dropped
    -> read() = (tags in order, repeats kept; removed tags in order, no repeats)

Self-check + words/test_vectors.json:  python wordread.py
"""
import json, os

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'words')


def _lines(name):
    out = []
    for ln in open(os.path.join(DIR, name), encoding='utf-8').read().split('\n'):
        ln = ln.strip()
        if ln and not ln.startswith('#'):
            out.append(ln)
    return out


STOP = {w for ln in _lines('stop.txt') for w in ln.split(' ') if w}
FOLD = {}
for _ln in _lines('fold.txt'):
    _to, _, _chars = _ln.partition(' ')
    for _ch in _chars:
        if _ch != ' ':
            FOLD.setdefault(_ch, _to)
_P = json.load(open(os.path.join(DIR, 'phrases.json'), encoding='utf-8'))
NEG, SOFT, MEASURE = set(_P['neg']), set(_P['soft']), set(_P['measure'])
OR, AND = '|', '&'                   # list markers in terms(): "or" / "nor", and a kept "and"


def toks(text):
    """Raw tokens. Same code as python/rpgtui/art/looks.py toks()."""
    out, cur = [], []
    for ch in text or '':
        if 0x300 <= ord(ch) <= 0x36F:
            continue
        for c in FOLD.get(ch, ch):
            o = ord(c)
            if 65 <= o <= 90:
                o += 32
            if 97 <= o <= 122 or 48 <= o <= 57:
                cur.append(chr(o))
            elif cur:
                out.append(''.join(cur))
                cur = []
    if cur:
        out.append(''.join(cur))
    return out


def tokenize(text):
    """Same as python/rpgtui/art/looks.py tokenize(): toks, drop shorter than 3, drop stop words."""
    return [t for t in toks(text) if len(t) >= 3 and t not in STOP]


def _kept(t):
    return len(t) >= 3 and t not in STOP


def base(text):
    """tokenize() that keeps the negators (no, not, without ...) and the list words. Steps 1-4."""
    tk = toks(text)
    return [t for i, t in enumerate(tk) if t in NEG or t in ('or', 'nor') or _kept(t)
            or (t == 'and' and i + 1 < len(tk) and _kept(tk[i + 1]) and tk[i + 1] not in NEG)]


def _conj(t):
    return t in ('or', 'nor', 'and')


def _owners(s):
    """Split a string after every possessive -> [(piece, its last word is an owner)]. A possessive is a letter
    or digit, an apostrophe (' or U+2019), "s", then no letter or digit."""
    out, start, i, n = [], 0, 1, len(s)
    while i + 1 < n:
        if s[i] in "'\u2019" and s[i + 1] in 'sS' and s[i - 1].isalnum() and not (i + 2 < n and s[i + 2].isalnum()):
            out.append((s[start:i], True))
            start = i = i + 2
        i += 1
    return out + [(s[start:], False)]


PHRASES = {}
for _k, _v in _P['phrases'].items():
    _key = tuple(t for t in base(_k) if not _conj(t))
    assert _key and _key not in PHRASES and not NEG & set(_key), ('bad phrase key', _k)
    PHRASES[_key] = _v.split()
MAXLEN = max(len(k) for k in PHRASES)


def _strings(text):
    return [text or ''] if isinstance(text, str) or text is None else list(text)


def _phrase(b, i, colour):
    """The longest phrase starting at b[i] -> (its words, index after it, colour tokens stepped over) | None.
    Colour words may stand between a phrase's tokens ("long black coat"); the last token may be plural."""
    for n in range(MAXLEN, 0, -1):
        win, skipped, j = [], [], i
        while j < len(b) and len(win) < n and b[j] not in NEG:
            if win and colour and colour(b[j]):
                skipped.append(b[j])
            elif not _conj(b[j]):
                win.append(b[j])
            j += 1
        if len(win) < n or (n == 1 and skipped):
            continue
        last = win[-1]
        for cand in (last, last[:-2] if last.endswith('es') else '', last[:-1] if last.endswith('s') else ''):
            if cand and tuple(win[:-1] + [cand]) in PHRASES:
                return PHRASES[tuple(win[:-1] + [cand])], j, skipped
    return None


def terms(text, colour=None, owners=False):
    """Step 5 -> [None (a negator) | OR | AND (list words) | (words, is_phrase, is_owner)]. `text` is a string or a
    list of strings; a phrase never spans two strings. colour(token) -> bool: the kit's colour words, which a
    phrase may step over. owners=True: a possessive ends its string and marks its term."""
    out = []
    for s0 in _strings(text):
        for s, own in (_owners(s0) if owners else [(s0, False)]):
            b, i, first = base(s), 0, len(out)
            while i < len(b):
                if b[i] in NEG:
                    out.append(None)
                elif _conj(b[i]):
                    out.append(AND if b[i] == 'and' else OR)
                else:
                    hit = _phrase(b, i, colour)
                    if hit:
                        out += [([c], False, False) for c in hit[2]] + [(hit[0], True, False)]
                        i = hit[1]
                        continue
                    out.append(([b[i]], False, False))
                i += 1
            tk = toks(s)
            if own and len(out) > first and isinstance(out[-1], tuple) and tk and b and tk[-1] == b[-1]:
                out[-1] = (out[-1][0], out[-1][1], True)
    return out


def plain(text):
    """The words after phrases, negators and '-words' left out. For lookups that are not tag lookups (place kind)."""
    return [w for t in terms(text) if isinstance(t, tuple) for w in t[0] if w[0] != '-']


def lookup(w, exact, syn):
    """exact, then syn, then the same without a trailing 'es', then without a trailing 's'. None = unknown."""
    for c in (w, w[:-2] if w.endswith('es') else None, w[:-1] if w.endswith('s') else None):
        if c:
            if c in exact:
                return c
            if c in syn:
                return syn[c]
    return None


def _next(R, i, d, colours):
    """The index of the term next to R[i] on side d (colour terms skipped), or None at a negator / list word / end."""
    j = i + d
    while 0 <= j < len(R) and isinstance(R[j], list) and R[j] and all(t in colours for t, _, _ in R[j]):
        j += d
    return j if 0 <= j < len(R) and isinstance(R[j], list) else None


def _has(R, j, tags):
    return j is not None and any(t in tags and not m for t, m, _ in R[j])


def read(text, exact, syn, stop=(), colours=(), amb=(), things=None, bound=None, loose=()):
    """Steps 5-9 -> (tags, removed). `amb` is given for world text only; things / bound / loose: steps 6b, 6c."""
    R, meas = [], set()                               # per term: None | OR | AND | [(tag, is "-word", soft)]
    for term in terms(text, (lambda w: lookup(w, exact, syn) in colours) if colours else None, things is not None):
        if not isinstance(term, tuple):
            R.append(term)
            continue
        ws, phrase, own = term
        if not phrase and ws[0] in stop:
            continue
        got = []
        for w in ws:
            t = lookup(w.lstrip('-'), exact, syn)
            if t and not (own and t not in things):
                got.append((t, w[0] == '-', not phrase and w in SOFT))
        if not phrase and (ws[0].isdigit() or ws[0] in MEASURE):
            meas.add(len(R))
        R.append(got)
    out, no, armed, miss, chain, since = [], [], False, 0, False, []      # out = [(tag, came from a soft word)]
    for i, got in enumerate(R):
        if got is None:
            armed, miss, chain = True, 0, False
            continue
        if not isinstance(got, list):                 # a list word: the negation goes on
            if chain and (got == OR or not since):
                no += [t for t in since if t not in no]
                armed, miss = True, 0
            chain = False
            continue
        if bound or loose:                            # 6c: is the word about a thing beside it?
            nx, pv = _next(R, i, 1, colours), _next(R, i, -1, colours)
            keep = []
            for g in got:
                if not g[1] and bound and g[0] in bound:
                    # an unknown word right after it takes the adjective with it ("long legs")
                    if not (_has(R, nx, bound[g[0]]) or (not (nx is not None and not R[nx]) and _has(R, pv, bound[g[0]]))):
                        continue
                if not g[1] and g[0] in loose and (i - 1 in meas or _has(R, nx, things or ())):
                    continue
                keep.append(g)
            got = keep
        if armed:
            if not got:
                miss += 1
                armed = miss < 2
            elif any(t not in colours for t, _, _ in got):
                no += [t for t, _, _ in got if t not in colours and t not in no]
                armed, chain, since = False, True, []
            continue                                  # colours after a negator go with what it removes
        if chain:
            if got and not any(m for _, m, _ in got):
                since += [t for t, _, _ in got if t not in colours]
            else:
                chain = False
        for t, minus, soft in got:
            if minus:
                if t not in no:
                    no.append(t)
            else:
                out.append((t, soft))
    out = [(t, s) for t, s in out if t not in no]
    if amb:
        hard = {}
        for t, s in out:
            if t in amb and not s:
                hard[t] = hard.get(t, 0) + 1
        if hard:
            top = max(hard.values())
            out = [(t, s) for t, s in out if t not in amb or hard.get(t, 0) * 3 >= top]
    return [t for t, _ in out], no


# ================================================================================================ self-check
CASES = ['Café-fog, the ELECTRIC trams; of ab', 'Straße déjà éa', 'a long coat and no hat', 'Straw hats, hard-hats; lab coats',
         'bare-headed, without a red scarf', 'ice canals and a coffin flat near the train station', 'no fixed abode, hat',
         'City Council tea house; music room', 'not a guard: clean-shaven', 'no hat or cloak; without hat and scarf, and a cane',
         'a fighter\u2019s build, the hat\'s brim; salt and pepper hair']


def demo():
    assert tokenize('Café-fog, the ELECTRIC trams; of ab') == ['cafe', 'fog', 'electric', 'trams']
    assert toks('Straße déjà') == ['strasse', 'deja'] and toks('éa') == ['ea'] and toks(None) == []
    assert base('a long coat and no hat, without it') == ['long', 'coat', 'no', 'hat', 'without']
    assert terms('long coats, no straw hat') == [(['trenchcoat', 'coat'], True, False), None, (['straw', 'hat'], True, False)]
    assert terms(['long', 'coat']) == [(['long'], False, False), (['coat'], False, False)], 'a phrase never spans two strings'
    assert base('no hat or cloak, without hat and scarf and a cane') == ['no', 'hat', 'or', 'cloak', 'without', 'hat', 'and', 'scarf', 'cane']
    assert terms('hat and scarf nor cane')[1::2] == [AND, OR] and plain('hat and scarf or cane') == ['hat', 'scarf', 'cane']
    assert _owners("a fighter's build, the boss\u2019s hat. It's 'so' Jones'") == [('a fighter', True), (' build, the boss', True), (' hat. It', True), (" 'so' Jones'", False)]
    assert terms("a fighter's lean build", owners=True)[0] == (['fighter'], False, True) and terms("a fighter's build")[0] == (['fighter'], False, False)
    assert terms('long black and tan coats', lambda w: w in ('black', 'tan')) == [(['black'], False, False), (['tan'], False, False), (['trenchcoat', 'coat'], True, False)]
    assert plain('Bare-headed at the train station') == ['station', 'train']
    ex, syn = {'hat', 'coat', 'trenchcoat', 'scarf', 'red', 'castle', 'modern', 'beard'}, {'tram': 'modern', 'fantasy': 'castle', 'keep': 'castle'}
    rd = lambda t, **k: read(t, ex, syn, colours={'red'}, **k)
    assert rd('a long coat, no hat') == (['trenchcoat', 'coat'], ['hat'])
    assert rd('a long red coat; red long coats') == (['red', 'trenchcoat', 'coat', 'red', 'trenchcoat', 'coat'], [])
    assert rd('no long red coat, a hat') == (['hat'], ['trenchcoat', 'coat'])
    assert rd('hat. Later: without his usual red scarf, hats') == (['hat', 'hat'], ['scarf'])
    assert rd('no fixed abode, hat') == (['hat'], []), 'two unknown words end a negation'
    assert rd('bare-headed, a hat, clean shaven') == ([], ['hat', 'beard'])
    assert rd('modern fantasy with trams', amb={'castle', 'modern'}) == (['modern', 'modern'], [])
    assert rd('a fantasy', amb={'castle', 'modern'}) == (['castle'], []), 'a bare genre word still counts when alone'
    assert rd('trams trams trams trams, one keep', amb={'castle', 'modern'})[0] == ['modern'] * 4
    assert rd('trams and a keep', amb={'castle', 'modern'})[0] == ['modern', 'castle']
    # negation over a list; owners; bound and loose adjectives
    assert rd('no hat or beard, a scarf') == (['scarf'], ['hat', 'beard']) and rd('no hat or red scarf, a coat') == (['coat'], ['hat', 'scarf'])
    assert rd('without hat and scarf; coat') == (['coat'], ['hat', 'scarf']) and rd('no hat and a scarf') == (['scarf'], ['hat'])
    assert rd('no hat, scarf or coat') == ([], ['hat', 'scarf', 'coat']) and rd('no hat, a scarf and coat') == (['scarf', 'coat'], ['hat'])
    ex2, syn2 = ex | {'long', 'hair', 'guard', 'heavy', 'female'}, {**syn, 'fighter': 'guard', 'mother': 'female'}
    r2 = lambda t: read(t, ex2, syn2, colours={'red'}, things={'hat', 'coat', 'scarf', 'hair', 'beard'},
                        bound={'long': ['hair', 'beard']}, loose={'heavy'})
    assert r2("a fighter's build, her mother's hair, the hat's brim, a guard") == (['hair', 'hat', 'guard'], [])
    assert r2('long red hair; hair worn long; hair, long legs; a long scarf') == (['long', 'red', 'hair', 'hair', 'long', 'hair', 'scarf'], [])
    assert r2('a heavy red coat, a heavy guard, heavy') == (['red', 'coat', 'heavy', 'guard', 'heavy'], [])
    assert r2('176 cm heavy; six feet heavy; a 40 year old heavy guard') == (['heavy', 'guard'], [])
    assert read("a fighter's long legs", ex2, syn2) == (['guard', 'long'], []), 'off unless the kit asks'
    app = os.path.join(os.path.dirname(os.path.dirname(DIR)), 'python', 'rpgtui', 'data')
    if os.path.isdir(app):                            # the two tables must stay the app's own, byte for byte
        for mine, theirs in (('fold.txt', 'looks_fold.txt'), ('stop.txt', 'looks_stop.txt')):
            assert open(os.path.join(DIR, mine), 'rb').read() == open(os.path.join(app, theirs), 'rb').read(), mine
    doc = {'format': 'lorebound-words-vectors/1', 'cases': [
        {'text': t, 'toks': toks(t), 'tokenize': tokenize(t), 'base': base(t),
         'terms': [None if x is None else x[0] for x in terms(t)], 'plain': plain(t)} for t in CASES]}
    with open(os.path.join(DIR, 'test_vectors.json'), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    print(f'wordread ok: {len(PHRASES)} phrases, {len(STOP)} stop words, {len(FOLD)} folds, {len(CASES)} vectors')


if __name__ == '__main__':
    demo()
