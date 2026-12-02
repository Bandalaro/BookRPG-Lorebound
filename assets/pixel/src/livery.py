"""Faction colours shared by the room composer (rooms.py) and the NPC kit (npcgen.livery).

    faction_seed(world_key, faction_id)            -> fnv1a32("world|faction")
    colours(seed, words=())                        -> {'primary', 'secondary', 'accent'} as '#rrggbb'

Same numbers as npcgen.livery(): i = roll(s,'c1') % 18, j = (i + 3 + roll(s,'c2') % 12) % 18, k = roll(s,'c3') % 6
bumped until the accent is >= 70 luma away from the primary. Faction WORDS override the hash: the first colour
word names the primary, the second (different) one the secondary, an accent word (gold / silver / ...) the accent.
Integer-only; LIVERY / ACCENT must stay identical to npc/vocab.json "livery" / "livery_accent".
"""
LIVERY = ['#a8242e', '#d84a2a', '#d8862a', '#c8a030', '#6a7a2a', '#2f7a3a', '#2a8a7a', '#1e6a7a', '#4a9ad8',
          '#2a4a9a', '#3a2f7a', '#7a3aa8', '#b03a8a', '#d87a9a', '#e8e4d8', '#1e1e28', '#7a7a86', '#6a4a30']
ACCENT = ['#f0ece0', '#e8c040', '#16141c', '#d82a3a', '#3ad0e0', '#c8ccd8']
# colour word -> LIVERY index (already-tokenised lowercase words; plural / synonyms are the caller's tokenizer's job)
COLOUR_WORDS = dict(red=0, crimson=0, blood=0, ruby=0, scarlet=1, vermilion=1, orange=2, amber=2, ember=2, yellow=3, golden=3,
                    olive=4, moss=4, green=5, emerald=5, jade=6, teal=7, sea=7, azure=8, sky=8, cyan=8, blue=9, sapphire=9,
                    cobalt=9, indigo=10, midnight=10, violet=11, purple=11, magenta=12, plum=12, pink=13, rose=13, white=14,
                    ivory=14, pale=14, frost=14, snow=14, black=15, shadow=15, obsidian=15, night=15, grey=16, gray=16,
                    iron=16, steel=16, ash=16, stone=16, brown=17, bronze=17, copper=17, rust=17, wood=17)
ACCENT_WORDS = dict(white=0, ivory=0, pearl=0, gold=1, golden=1, sun=1, brass=1, black=2, onyx=2, red=3, crimson=3,
                    cyan=4, neon=4, glass=4, silver=5, steel=5, chrome=5, moon=5)


def fnv1a32(data: bytes) -> int:     # same as python/rpgtui/ui/hud.py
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


def roll(seed: int, key: str) -> int:    # same as npcgen.roll
    return fmix32(fnv1a32(f'{seed}:{key}'.encode()))


def faction_seed(world_key: str, faction_id: str) -> int:
    return fnv1a32(f'{world_key}|{faction_id}'.encode('utf-8'))


def _lum(hx):
    r, g, b = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
    return (r * 3 + g * 6 + b) // 10


def colours(seed: int, words=()):
    """words = lowercase tokens of the faction's name / description, in order."""
    n = len(LIVERY)
    i = roll(seed, 'c1') % n
    j = (i + 3 + roll(seed, 'c2') % (n - 6)) % n
    k = roll(seed, 'c3') % len(ACCENT)
    named, first = [], None
    for w in words:
        if w in COLOUR_WORDS and COLOUR_WORDS[w] not in named:
            named.append(COLOUR_WORDS[w])
            first = first or w
    if named:
        if j == named[0]:
            j = i
        i = named[0]
        if len(named) > 1:
            j = named[1]
    fixed = next((ACCENT_WORDS[w] for w in words if w in ACCENT_WORDS and w != first), None)
    if fixed is not None:
        k = fixed
    for _ in range(len(ACCENT)):                      # words may name a clashing accent: still bumped
        if abs(_lum(ACCENT[k]) - _lum(LIVERY[i])) >= 70:
            break
        k = (k + 1) % len(ACCENT)
    return {'primary': LIVERY[i], 'secondary': LIVERY[j], 'accent': ACCENT[k]}


if __name__ == '__main__':
    s = faction_seed('wuxia', 'Azure Cloud Sect')
    assert colours(s) == colours(s) and colours(s, ['azure', 'cloud', 'sect'])['primary'] == LIVERY[8]
    assert colours(s, ['black', 'gold'])['primary'] == LIVERY[15] and colours(s, ['black', 'gold'])['accent'] == ACCENT[1]
    for x in range(400):
        c = colours(x)
        assert c['primary'] != c['secondary'] and abs(_lum(c['accent']) - _lum(c['primary'])) >= 70
    print('ok', colours(s))
