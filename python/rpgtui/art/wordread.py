"""THE word reader of the art kits (npckit, roomkit) + the hashing and faction colours they share.

Exact port of assets/pixel/src/wordread.py and livery.py (runtime parts). The base tokenizer IS
looks.toks / looks.tokenize (same code, same data/looks_fold.txt + looks_stop.txt); on top of it:
phrases, negation, ambience (docs/features/npc-generator.md § Tokenizer). Feed it RAW text
(index.db looks.text), never looks.words. Integer / ASCII logic only, no regex.

Self-check (data/kits/words/test_vectors.json): python -m rpgtui.art.wordread
"""
from __future__ import annotations

import json
from pathlib import Path

from .looks import STOP, tokenize, toks

KITS = Path(__file__).resolve().parent.parent / "data" / "kits"
_P = json.loads((KITS / "words" / "phrases.json").read_text(encoding="utf-8"))
NEG, SOFT, MEASURE = set(_P["neg"]), set(_P["soft"]), set(_P["measure"])
OR, AND = "|", "&"                   # list markers in terms(): "or" / "nor", and a kept "and"


# ---------------- copied from assets/pixel/src/wordread.py (steps 4-9 are documented there) ----------------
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


def strings(text):
    return [text or ''] if isinstance(text, str) or text is None else list(text)


def words(text) -> list:
    """Base tokens of a string or a list of strings."""
    return [t for x in strings(text) for t in tokenize(x)]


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
    for s0 in strings(text):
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


# ----------------------------- hashing -----------------------------

def fnv1a32(data: bytes) -> int:     # same as hud.fnv1a32
    h = 0x811C9DC5
    for b in data:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


def fmix32(h: int) -> int:
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    return h ^ (h >> 16)


def roll(seed: int, key: str) -> int:
    return fmix32(fnv1a32(f"{seed}:{key}".encode()))


def seed_of(world_key: str, eid: str) -> int:
    return fnv1a32(f"{world_key}|{eid}".encode("utf-8"))


# ----------------------------- faction colours (livery.py) -----------------------------

LIVERY = ["#a8242e", "#d84a2a", "#d8862a", "#c8a030", "#6a7a2a", "#2f7a3a", "#2a8a7a", "#1e6a7a", "#4a9ad8",
          "#2a4a9a", "#3a2f7a", "#7a3aa8", "#b03a8a", "#d87a9a", "#e8e4d8", "#1e1e28", "#7a7a86", "#6a4a30"]
ACCENT = ["#f0ece0", "#e8c040", "#16141c", "#d82a3a", "#3ad0e0", "#c8ccd8"]
COLOUR_WORDS = dict(red=0, crimson=0, blood=0, ruby=0, scarlet=1, vermilion=1, orange=2, amber=2, ember=2, yellow=3,
                    golden=3, olive=4, moss=4, green=5, emerald=5, jade=6, teal=7, sea=7, azure=8, sky=8, cyan=8,
                    blue=9, sapphire=9, cobalt=9, indigo=10, midnight=10, violet=11, purple=11, magenta=12, plum=12,
                    pink=13, rose=13, white=14, ivory=14, pale=14, frost=14, snow=14, black=15, shadow=15,
                    obsidian=15, night=15, grey=16, gray=16, iron=16, steel=16, ash=16, stone=16, brown=17,
                    bronze=17, copper=17, rust=17, wood=17)
ACCENT_WORDS = dict(white=0, ivory=0, pearl=0, gold=1, golden=1, sun=1, brass=1, black=2, onyx=2, red=3, crimson=3,
                    cyan=4, neon=4, glass=4, silver=5, steel=5, chrome=5, moon=5)


def _lum(hx):
    r, g, b = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
    return (r * 3 + g * 6 + b) // 10


def colours(seed: int, ws=()):
    """Faction primary / secondary / accent; ws = base tokens of the faction's text, in order."""
    n = len(LIVERY)
    i = roll(seed, "c1") % n
    j = (i + 3 + roll(seed, "c2") % (n - 6)) % n
    k = roll(seed, "c3") % len(ACCENT)
    named, first = [], None
    for w in ws:
        if w in COLOUR_WORDS and COLOUR_WORDS[w] not in named:
            named.append(COLOUR_WORDS[w])
            first = first or w
    if named:
        if j == named[0]:
            j = i
        i = named[0]
        if len(named) > 1:
            j = named[1]
    fixed = next((ACCENT_WORDS[w] for w in ws if w in ACCENT_WORDS and w != first), None)
    if fixed is not None:
        k = fixed
    for _ in range(len(ACCENT)):
        if abs(_lum(ACCENT[k]) - _lum(LIVERY[i])) >= 70:
            break
        k = (k + 1) % len(ACCENT)
    return {"primary": LIVERY[i], "secondary": LIVERY[j], "accent": ACCENT[k]}


def demo() -> None:
    doc = json.loads((KITS / "words" / "test_vectors.json").read_text(encoding="utf-8"))
    for c in doc["cases"]:
        t = c["text"]
        got = {"toks": toks(t), "tokenize": tokenize(t), "base": base(t),
               "terms": [None if x is None else x[0] for x in terms(t)], "plain": plain(t)}
        for k, v in got.items():
            assert v == c[k], (t, k, v, c[k])
    ex = {"hat", "coat", "trenchcoat", "scarf", "red", "castle", "modern", "beard"}
    syn = {"tram": "modern", "fantasy": "castle", "keep": "castle"}
    assert read("no long red coat, a hat", ex, syn, colours={"red"}) == (["hat"], ["trenchcoat", "coat"])
    assert read("modern fantasy with trams", ex, syn, amb={"castle", "modern"}) == (["modern", "modern"], [])
    assert terms(["long", "coat"]) == [(["long"], False, False), (["coat"], False, False)]
    assert read("no hat or beard, a scarf", ex, syn) == (["scarf"], ["hat", "beard"])
    assert read("a keep's long red coat, 176 cm modern", ex, syn, colours={"red"}, things={"coat"}, loose={"modern"}) == (["red", "trenchcoat", "coat"], [])
    s = seed_of("wuxia", "Azure Cloud Sect")
    assert colours(s, ["black", "gold"]) == {**colours(s, ["black", "gold"]), "primary": LIVERY[15], "accent": ACCENT[1]}
    bake = Path(__file__).resolve().parents[3] / "assets" / "pixel"     # dev tree only: the bake output IS the shipped copy
    if (bake / "words").is_dir():
        for f in ("npc/atlas.json", "npc/vocab.json", "npc/test_vectors.json", "rooms/atlas.json", "rooms/vocab.json",
                  "rooms/test_vectors.json", "words/phrases.json", "words/test_vectors.json"):
            if f == "npc/atlas.json":                               # shipped as pxb/1: compare the pixels it decodes to
                import sys
                sys.path.insert(0, str(bake / "src"))
                import pack_art
                from . import artbin
                same = pack_art._same(pack_art.unpack_doc(*artbin.load(KITS / f)), json.loads((bake / f).read_bytes()))
            else:
                same = (bake / f).read_bytes() == (KITS / f).read_bytes()
            assert same, f"{f}: run assets/pixel/src/port_npckit.py + port_roomkit.py"
    else:
        print(f"wordread: bake parity skipped (no {bake / 'words'})")
    print(f"wordread ok — {len(doc['cases'])}/{len(doc['cases'])} word vectors, {len(PHRASES)} phrases")


if __name__ == "__main__":
    demo()
