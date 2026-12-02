"""Source of npc/vocab.json: every table the NPC generator reads at run time (tokenizer, synonyms, stop words,
colour words, priorities, weights, palettes). `build(atlas)` adds the two tables derived from the kit itself
(the tag list and the tag -> colour-slot map). The runtime (npcgen.py) reads only the resulting dict / JSON.
"""

# dropped before any lookup: function words, and descriptive words that would otherwise hit a tag by accident
STOP = '''the and for with that this from into over under onto upon than then them they their there here have has had was were are
not but its own out off any all one two three few some more most very just only also still even ever each both such
who whom what when where which while about after before between through against without within below above behind beside
old young little small big large thin wide high low light dark deep pale bright plain cut worn wears wearing
wear new fine good bad left right front open closed half full top bottom side back'''.split()

# word -> tag. One line per tag: every word on the right resolves to the tag on the left.
_SYN = '''
silk: jade sect dynasty pagoda bamboo terrace wuxia xianxia murim samurai ninja shogun lotus jianghu cultivator cultivation eastern orient oriental paddy calligraphy dojo ronin geisha kungfu martial
castle: medieval knight kingdom keep feudal dungeon tavern fantasy village realm throne fortress citadel
modern: tram city urban office clinic car subway apartment business contemporary metro bus highway mall cafe hospital university college suburb company television radio internet factory
neon: chrome cyber cyberpunk megacorp holo synth augmented netrunner arcology dystopia dystopian
scifi: android robot starship space orbital laser future futuristic mech mecha drone spaceship spacecraft galaxy galactic alien colony
occult: gothic haunted ghost eldritch cult vampire crypt grave graveyard coven demon seance curse cursed undead horror ritual asylum
noir: smoke jazz speakeasy gangster mob mafia detective gumshoe prohibition casino racket
manor: regency victorian ballroom court courtly aristocracy carriage estate duchy gaslight steam steampunk salon opera palace baroque
frontier: dust saloon wasteland ranch outlaw prairie canyon western cowboy mesa scrap apocalypse
desert: dune dunes sand sands oasis bazaar caravan nomad bedouin sultan sultanate caliph caliphate arabian
school: academy classroom highschool campus homeroom schoolyard
north: frost fjord longship viking snow ice tundra saga mead norse glacier winter frozen arctic taiga
sea: harbor harbour ship sail pirate ocean island dock wharf maritime naval fishing coast coastal quay
guard: soldier sentry sergeant watchman cop constable trooper bodyguard bouncer warden enforcer security warrior fighter mercenary commander captain police militia defender paladin
merchant: shopkeeper vendor trader peddler innkeeper barkeep bartender clerk broker dealer grocer financier banker shop seller salesman
noble: lord duke duchess baron count prince princess king queen emperor empress heir heiress patriarch matriarch aristocrat royal highborn chairman ceo celebrity
thug: bandit thief robber goon mugger brute raider assassin smuggler punk hitman cutthroat rogue criminal assassination
priest: priestess monk nun abbot bishop cleric reverend pastor shaman acolyte faith fellowship church chapel temple shrine saint taoist funeral
scholar: professor teacher librarian scribe archivist student researcher scientist sage tutor analyst historian botanist academic institute research scholarship laboratory lab
servant: maid butler waiter waitress cook chef steward attendant valet porter janitor housekeeper
commoner: farmer villager peasant beggar fisherman citizen refugee civilian
worker: labor labour laborer labourer miner dockhand docker union maintenance mechanic technician electrician lineman builder construction engineer
smith: blacksmith weaponsmith forge artifactor artificer tinker armorer carpenter mason welder repair workshop smithing craftsman maker
mage: wizard witch sorcerer sorceress warlock alchemist enchanter seer oracle necromancer caster
healer: doctor nurse physician medic apothecary herbalist surgeon medical
hunter: ranger scout tracker trapper adventurer bounty
performer: bard singer dancer musician actor actress jester minstrel idol entertainer
official: magistrate mayor minister judge envoy bureaucrat governor chancellor councilor council lawyer secretary commissioner chief director regulator authority registrar registry officer government civic inspector
sailor: bosun mate navigator helmsman mariner seaman ferry
reporter: journalist broadcaster broadcast news press media correspondent photographer documentary
athlete: brawler boxer sport sporting contest league champion wrestler runner player competitor
courier: messenger delivery deliveries postman postal
female: woman girl lady mother sister daughter wife heroine
male: man boy father brother son husband gentleman
elder: elderly ancient grandmother grandfather granny grandpa venerable retired
child: kid toddler urchin
slim: slender lean wiry lanky skinny gaunt willowy
broad: burly hulking stocky broadshouldered
brawny: muscular muscled athletic
stout: fat portly rotund plump
heavy: heavyset
petite: tiny dainty
tall: towering statuesque
grey: gray
gold: golden
blonde: blond
armor: armour armored armoured tank
helmet: helm
hood: hooded
glasses: spectacles eyeglasses
sunglasses: shades
eyepatch: patch
scar: scarred
beard: bearded
moustache: mustache mustached whiskers
braid: plait plaited
bob: chin bobbed
bald: hairless
curly: curls curled
messy: tousled unruly unkempt disheveled dishevelled
slick: slicked oiled
fringe: forelock
boots: boot
sandals: sandal
sneakers: trainers
gloves: glove gloved
overalls: dungarees
uniform: uniformed livery
suit: suited tuxedo corporation corporate corp
tie: necktie
scarf: shawl
tattoo: tattooed inked
implant: augment cybernetic cybernetics
pants: breeches
dress: frock sundress
robe: hanfu vestments
coat: overcoat greatcoat
cape: capelet
tee: tshirt
fur: furs furred
staff: stave
sword: blade katana saber sabre rapier longsword swordsman duelist
spear: lance pike javelin spearman
bow: longbow archer
dagger: stiletto
gun: firearm
pistol: revolver handgun
hammer: mallet
wrench: spanner
book: tome grimoire ledger
umbrella: parasol
bag: sack
microphone: mic
phone: smartphone
hat: brimmed
cap: capped
straw: thatch
mask: masked
bandage: bandaged
wrinkled: wrinkles weathered
freckles: freckled
ring: circle coil
flame: fire
sun: sunrise dawn daybreak
moon: night
wave: water
bird: raven hawk eagle sparrow wing
flower: rose lily
gem: glass jewel
feather: plume
bolt: spark
hair: haired
eyes: eyed
emblem: crest sigil insignia
trim: piping edging
clothes: clothing garb outfit attire
'''

# colour words. `colors_by_slot` overrides the hex when the word lands on hair / eyes (red hair is not signal red).
COLORS = {'black': '#1e1e28', 'white': '#f0ece0', 'grey': '#8a8a92', 'silver': '#c8ccd8', 'gold': '#e2b23c', 'red': '#c8302e',
          'crimson': '#a8242e', 'scarlet': '#d8362e', 'maroon': '#6a2a3a', 'burgundy': '#7a2a3a', 'orange': '#d8862a',
          'amber': '#e8a030', 'yellow': '#e8c040', 'green': '#2f7a3a', 'olive': '#6a7a2a', 'emerald': '#2a8a5a',
          'teal': '#2a8a7a', 'turquoise': '#3ac0d0', 'cyan': '#3ac0d0', 'blue': '#3a6ab0', 'navy': '#2a3a6a', 'azure': '#4a9ad8',
          'indigo': '#3a2f7a', 'purple': '#7a3aa8', 'violet': '#8a5ad0', 'lavender': '#c0b8e0', 'pink': '#e88aa8',
          'magenta': '#d83a9a', 'brown': '#6a4a30', 'tan': '#c8a878', 'beige': '#e8dcc0', 'cream': '#e8dcc0', 'ivory': '#f4f0e0',
          'khaki': '#a89a6a', 'chestnut': '#7a4a2a', 'auburn': '#9a4a2a', 'copper': '#b8642a', 'ginger': '#c8642a',
          'blonde': '#d8b25a', 'platinum': '#ece0b8', 'charcoal': '#3a3a46', 'rust': '#a8502a', 'bronze': '#a87a3a', 'hazel': '#7a8a5a'}
COLORS_BY_SLOT = {
    'h': {'black': '#1c1a22', 'brown': '#5a3a28', 'red': '#b8442a', 'white': '#e4e4ea', 'grey': '#9a9aa2', 'silver': '#c8c8d0', 'gold': '#d8b25a'},
    'e': {'black': '#2a2a36', 'brown': '#5a3a2a', 'red': '#e82030', 'blue': '#3a6fd8', 'green': '#4a8a5a', 'grey': '#6a7a8a', 'gold': '#e8c040',
          'amber': '#c88a30', 'violet': '#8a5ad0'},
}
HAIR_COLORS = ['chestnut', 'auburn', 'ginger', 'blonde', 'platinum']       # with no noun after them they still mean hair

# which palette slot a colour word lands on when it stands before a tag: by the layer most of the tag's parts live in
LAYER_SLOT = {'hair': 'h', 'facial': 'h', 'eyes': 'e', 'torso': 't', 'sleeves': 't', 'lower': 'b', 'footwear': 'o', 'headwear': 'c',
              'back': 'k', 'neck': 'y', 'emblem': 'y', 'facewear': 'q', 'prop': 'p', 'mark': 'a', 'armor': 'm', 'cloak': 'k'}
SLOT_WORDS = {'hair': 'h', 'eyes': 'e', 'skin': 's', 'emblem': 'g', 'trim': 'a', 'clothes': 't'}   # tags that are only a slot

# person words: tag -> [trait, value]
PERSON = {'female': ['g', 'f'], 'male': ['g', 'm'], 'elder': ['age', 'elder'], 'child': ['age', 'child'],
          'slim': ['build', 'slim'], 'broad': ['build', 'broad'], 'brawny': ['build', 'brawny'], 'stout': ['build', 'stout'],
          'heavy': ['build', 'heavy'], 'petite': ['build', 'petite'], 'squat': ['build', 'squat'], 'tall': ['build', 'tall']}
# who a person is (raw tokens, not tags: "queen" stays the noble tag AND reads female). 'x' counts only on a
# `pronouns:` / `gender:` line; elsewhere "they" is too often plural to mean anything.
GENDER = {**{w: 'f' for w in (
    'she her hers herself woman girl lady female wife mother mom mum sister daughter aunt niece grandmother granny '
    'actress queen heroine duchess princess empress priestess widow bride girlfriend matriarch madam madame dame '
    'countess baroness maiden nun abbess hostess waitress seamstress sorceress mistress goddess lass').split()},
          **{w: 'm' for w in (
    'he him his himself man boy gentleman male husband father dad brother son uncle nephew grandfather '
    'actor king hero duke prince emperor widower groom boyfriend patriarch sir lord baron monk abbot '
    'waiter sorcerer lad').split()},
          **{w: 'x' for w in 'they them theirs themself themselves nonbinary enby neutral'.split()}}
ABOUT = ['pronouns', 'gender', 'identity', 'expression']   # card lines read for who the person is, never drawn

V = {
    'format': 'npc-vocab/3',
    # who wins a layer, strongest first (documentation for ports; the order is what npc_spec implements)
    'priority': ['npc_words', 'faction_livery', 'role_words', 'world_words', 'seed'],
    'stop': STOP, 'colors': COLORS, 'colors_by_slot': COLORS_BY_SLOT, 'hair_colors': HAIR_COLORS, 'person': PERSON,
    'gender': GENDER, 'about': ABOUT,
    # part weight = base (32, or `rare_weight` for parts marked rare, or `weight[...]`), x world_boost when one of the
    # world's words is on the part, // clash_div (min 1) when the world names an ambience and the part belongs to others
    'base_weight': 32, 'rare_weight': 4, 'world_boost': 4, 'clash_div': 32,
    'weight': {'eyes/open': 192, 'eyes/lashes': 96, 'eyes/blank': 8, 'eyes/glow': 8, 'eyes/wink': 8, 'eyes/closed': 16, 'eyes/dot': 16,
               'eyes/cyber': 8, 'eyes/wide': 24, 'mouth/neutral': 128, 'mouth/dot': 48, 'mouth/smirk': 40, 'mouth/smile': 40, 'mouth/grin': 8,
               'mouth/open': 8, 'mouth/wide': 16, 'mouth/frown': 16, 'lower/pants': 96, 'footwear/shoes': 64, 'footwear/boots': 64,
               'facewear/mask_full': 8, 'facewear/menpo': 8, 'facewear/respirator': 16, 'facewear/domino': 16, 'facewear/blindfold': 8,
               'facewear/jaw_plate': 12, 'headwear/animal_ears': 8, 'headwear/horns': 8, 'headwear/halo': 8, 'headwear/hood_void': 16,
               'headwear/fox_mask': 12, 'hair/horror_long': 8, 'hair/afro': 16, 'hair/mohawk': 16, 'back/wings': 8, 'back/vampire_cape': 8,
               'torso/harness': 8, 'emblem/skull': 8, 'torso/rags': 16, 'torso/hivis': 16, 'torso/monk_wrap': 12},
    # chance (%) that an optional layer is worn: by the seed alone / when the role words name a part of that layer.
    # A part named by the NPC's own words is always worn.
    'presence': {'feature': 22, 'feature_role': 22, 'ink': 3, 'ink_role': 8, 'tattoo': 6, 'tattoo_role': 14, 'armor': 4,
                 'armor_role': 50, 'emblem': 30, 'emblem_role': 50, 'faction_armor': 35, 'member_armor': 6, 'brows': 85, 'facial_adult': 35, 'facial_elder': 70, 'mark': 20, 'mark_role': 40, 'facewear': 9, 'facewear_role': 30,
                 'headwear': 30, 'headwear_role': 55, 'back': 16, 'back_role': 45, 'neck': 16, 'neck_role': 45, 'prop': 10, 'prop_role': 70,
                 'member_headwear': 10, 'member_back': 8, 'faction_hat': 45, 'faction_back': 25},
    'age_weights': [['adult', 78], ['elder', 12], ['child', 10]],
    'build_weights': {'adult': [['average', 34], ['slim', 16], ['broad', 12], ['brawny', 8], ['stout', 7], ['heavy', 6], ['small', 7],
                                ['petite', 6], ['squat', 4], ['tall', 10]],
                      'elder': [['elder', 40], ['stout', 15], ['heavy', 10], ['petite', 20], ['average', 15]],
                      'child': [['child', 100]]},
    'strong_roles': ['guard', 'thug', 'smith', 'hunter', 'worker', 'athlete'], 'strong_builds': ['broad', 'brawny'],
    'default_arms': ['sleeve', 'sleeve', 'sleeve', 'cuffs', 'short', 'rolled', 'striped', 'gloves', 'armband', 'bandaged'],
    'livery_hats': ['headband', 'bandana', 'conical', 'douli_tassel', 'peaked_cap', 'beret', 'beanie', 'baseball_cap', 'fedora', 'bowler',
                    'flat_cap', 'cowl', 'turban', 'helmet_open', 'crested_helm', 'kabuto', 'cyber_helmet', 'headphones', 'goggles_up',
                    'tricorn', 'cowboy', 'ushanka', 'guan', 'circlet', 'feather_cap', 'scholar_hat', 'hardhat', 'headset', 'hood',
                    'knit_pom', 'fur_hat', 'nasal_helm', 'winged_helm', 'bike_helmet', 'bucket_hat', 'boater', 'headscarf', 'sweatband'],
    'livery_backs': ['cape', 'cloak_long', 'scarf_tails', 'banner', 'sword_back', 'twin_swords', 'mantle', 'fur_cloak', 'backpack', 'round_shield'],
    'livery_no_foot': ['barefoot', 'heels', 'flats'],
    'livery_no_lower': ['shorts', 'loincloth', 'torn', 'leggings', 'cyber_legs'],
    # negation: a removed word that stands for a whole layer ("no hat" also means no helmet, cap or hood)
    'no_layer': {'hat': 'headwear', 'beard': 'facial', 'armor': 'armor', 'tattoo': 'tattoo'},
    # layers a role word may fill only with a part that is at home in the world (a merchant gets no turban beside trams)
    'optional': ['brows', 'facial', 'mark', 'facewear', 'headwear', 'back', 'neck', 'prop', 'feature', 'ink', 'tattoo', 'armor', 'emblem'],
    # emblems by what the faction IS (its role words), used when its words name no emblem. Without role words: any
    # emblem but the grim ones, which only a faction's own words or roles can ask for.
    'emblem_for': {'official': ['name_tag', 'pin_badge', 'brooch', 'shoulder_sash', 'rank_chevrons', 'leather_belt', 'white_gloves'],
                   'priest': ['rope_belt', 'waist_sash', 'bead_bracelet', 'brooch'],
                   'healer': ['medic_armband', 'belt_pouch', 'potion_belt', 'name_tag'],
                   'scholar': ['brooch', 'pin_badge', 'belt_pouch', 'pocket_watch', 'key_ring'],
                   'worker': ['tool_belt', 'work_gloves', 'utility_belt', 'name_tag', 'wide_belt'],
                   'smith': ['tool_belt', 'work_gloves', 'wide_belt', 'leather_belt'],
                   'merchant': ['coin_purse', 'belt_pouch', 'rings', 'signet_ring', 'pocket_watch', 'key_ring'],
                   'sailor': ['rope_belt', 'wide_belt', 'waist_sash'],
                   'athlete': ['wristbands', 'hand_wraps', 'smartwatch'],
                   'reporter': ['name_tag', 'wristwatch', 'pin_badge', 'fanny_pack'],
                   'courier': ['fanny_pack', 'belt_pouch', 'smartwatch', 'fingerless_gloves'],
                   'guard': ['police_badge', 'wide_belt', 'studded_belt', 'leather_gloves', 'rank_chevrons', 'utility_belt'],
                   'noble': ['royal_sash', 'signet_ring', 'brooch', 'white_gloves', 'rings', 'cummerbund'],
                   'hunter': ['belt_pouches', 'leather_gloves', 'wide_belt', 'leather_belt'],
                   'mage': ['grimoire_chain', 'potion_belt', 'rings', 'bangles', 'waist_sash'],
                   'thug': ['studded_belt', 'spiked_bracelets', 'chain_belt', 'fingerless_gloves', 'button_pins']},
    # never part of a uniform unless the faction's own words or roles ask for it, never handed out by the seed
    # (the straps come only with their back item, see npc_spec)
    'emblem_grim': ['shackles', 'spiked_bracelets', 'hook_hand', 'cyber_arm', 'cyber_arm_right', 'cyber_legs', 'chest_port',
                    'arm_circuits', 'mourning_band', 'straps_pack', 'straps_backpack', 'straps_school_bag', 'straps_tank', 'straps_jetpack'],
    # genre lens (CAMPAIGN.md `genre_lens:`; the 21 lenses in skills/rpg-engine/references/genre-lenses) -> ambiences.
    # [] = the lens says nothing about where the story is (romance, comedy ...): the world's words decide.
    # A value that is not a key here is read as world words ("wuxia" -> silk).
    'lens': {'action': [], 'adventure': [], 'comedy': [], 'psychological': [], 'romance': [], 'seinen': [], 'shonen': [],
             'detective-fiction': ['noir', 'modern', 'manor'], 'mystery': ['noir', 'manor', 'modern'],
             'police-procedural': ['modern', 'noir'], 'mafia': ['noir', 'modern'], 'josei': ['modern'],
             'fantasy': ['castle', 'frontier', 'north', 'occult', 'sea', 'desert'],
             'isekai': ['castle', 'frontier', 'north', 'occult', 'sea', 'desert'],
             'horror': ['occult'], 'supernatural': ['occult', 'modern'],
             'mecha': ['scifi', 'neon', 'school'], 'science-fiction': ['scifi', 'neon'],
             'shojo': ['school', 'modern'], 'slice-of-life': ['modern', 'school'], 'sports': ['modern', 'school'],
             # no fence (lens words read as world words)
             'afterlife-office': [],
             'dungeon-core': [],
             'monster-rebirth': [],
             'tamer': [],
             'political-intrigue': [],
             'tower': [],
             'npc-hero': [],
             'mythic': [],
             'time-travel': [],
             'crafter': [],
             'military': [],
             'system-apocalypse': [],
             'regression': [],
             'shopkeeper': [],
             'post-apocalyptic': [],
             'magical-girl': [],
             'steampunk': [],
             'pulp-adventure': [],
             'survival': [],
             'palace-drama': [],
             'death-game': [],
             'wuxia': ['silk'],
             'alt-history': [],
             'reincarnation': [],
             'villainess': [],
             'litrpg': [],
             'transmigration': [],
             'cozy': [],
             'divine-kitchen': [],
             'educational': [],
             # 2026-11-29 lens batch (others read as world words / no fence)
             'cyberpunk': ['scifi', 'neon'],
             'space-opera': ['scifi'],
             'dystopian': ['scifi', 'neon'],
             'gothic': ['occult', 'manor'],
             'yokai': ['occult'],
             'noir': ['noir', 'modern'],
             'crime-heist': ['modern', 'noir'],
             'urban-fantasy': ['modern', 'occult'],
             'academy': ['school'],
             'pirate': ['sea'],
             'xuanhuan': ['silk'],
             'western': ['frontier', 'desert'],
             'grimdark': ['castle', 'frontier', 'north', 'occult', 'sea', 'desert'],
             'sword-and-sorcery': ['castle', 'frontier', 'north', 'occult', 'sea', 'desert'],
             'arthurian': ['castle', 'frontier', 'north', 'occult', 'sea', 'desert'],
             'fairy-tale': ['castle', 'frontier', 'north', 'occult', 'sea', 'desert'],
             'dark-lord': ['castle', 'frontier', 'north', 'occult', 'sea', 'desert'],
             'kingdom-builder': ['castle', 'frontier', 'north', 'occult', 'sea', 'desert'],
             'espionage': ['modern'],
             'legal-drama': ['modern'],
             'medical-drama': ['modern'],
             'idol': ['modern'],
             'superhero': ['modern'],
             'kaiju': ['modern'],
             'gate-hunter': ['modern'],
             'reverse-isekai': ['modern']},
    # a layer the person's own words may fill only when one of these words is said too ("rolled sleeves" is no tattoo)
    'need': {'tattoo': ['tattoo'], 'ink': ['face']},
    # the hero's equipment (STATE.md equipped row): slot -> the layers its item's words dress, strongest slot first.
    # equip_bare: those layers get nothing seeded when every slot that dresses them is present and empty.
    'equip_slots': [['both-hands', ['prop']], ['main-hand', ['prop']], ['off-hand', ['prop']], ['armor', ['armor']],
                    ['body', ['torso', 'lower', 'sleeves', 'footwear']], ['head', ['headwear', 'facewear']],
                    ['accessory', ['emblem', 'neck', 'facewear']]],
    'equip_bare': ['prop', 'armor', 'headwear'],
    # style / material words: on their own they never put a part on an optional layer ("a cyber jacket" is no cyber
    # helmet), they only rank the parts a real noun picked. build() adds the ambience words and their synonyms.
    'modifiers': ['leather', 'iron', 'steel', 'fur', 'wool', 'silk', 'studded', 'spiked', 'tribal', 'glowing', 'combat',
                  'tactical', 'military', 'formal', 'riding', 'hunting', 'padded', 'ragged', 'tattered', 'layered', 'frilled',
                  'feathered', 'beaded', 'striped', 'trimmed', 'flowing', 'loose', 'long', 'round', 'pointed', 'straight', 'holy',
                  'power', 'chrome', 'data', 'circuit', 'cybernetic', 'cyberware', 'armored', 'ballistic', 'evening', 'festival',
                  'mourning', 'ritual', 'prayer', 'royal', 'school', 'gym', 'biker', 'aviator', 'pilot', 'cavalry', 'legionary',
                  'gladiator', 'barbarian', 'buccaneer', 'cultist', 'knight', 'medieval', 'gothic', 'victorian', 'steampunk',
                  'western', 'cowboy', 'pirate', 'viking', 'samurai', 'wuxia', 'sect', 'jade', 'vampire', 'demon', 'mecha', 'mech',
                  'cyber', 'oni', 'kitsune', 'fox', 'wolf', 'cat', 'dragon', 'skull', 'star', 'moon', 'flower', 'fire', 'rune', 'runes',
                  'seal', 'cross', 'gem', 'button', 'formal', 'plate', 'mail', 'wrapped', 'cloth', 'vinyl', 'paper', 'mirror'],
    'beard_heads_off': ['long', 'heart', 'gaunt'],      # a seeded head under a beard is one of the jaws beards fit
    # ---------------- colour
    'skin': ['#f6d2b8', '#f0c39b', '#eec7a2', '#e8b890', '#d8a882', '#d6a47c', '#c08a62', '#a06a48', '#7a4e36', '#5a3a2a'],
    'skin_occult': ['#d8dde0', '#c8b8a8'],
    'hair_natural': ['#1c1a22', '#2a2440', '#3a2a22', '#5a3a28', '#7a4a2a', '#9a4a2a', '#c8642a', '#d8b25a', '#ece0b8', '#16141a'],
    'hair_fancy': ['#f0a0c0', '#4a7ad8', '#3ab8b0', '#8a5ad0', '#d8362e', '#5ab85a', '#c0b8e0', '#ff2fa0'],
    'hair_old': ['#9a9aa2', '#e4e4ea', '#c8c8d0', '#6a6a74'],
    'fancy_pct': {'silk': 5, 'castle': 8, 'modern': 12, 'neon': 50, 'occult': 18, 'noir': 0, 'manor': 3, 'frontier': 3, 'north': 2, 'sea': 3,
                  'scifi': 20, 'school': 15, 'desert': 2},
    'eye': ['#3a6fd8', '#5a3a2a', '#6a4a3a', '#4a8a5a', '#7a8a5a', '#4a6a8a', '#8a5ad0', '#c0407a', '#e8c040', '#2a2a36'],
    'eye_glow': ['#e82030', '#7affc8', '#00f0ff', '#e8c040', '#c090ff'],
    'metal': ['#b9c3cf', '#8a94a6', '#c8a848', '#5a606e', '#d0dae4'],
    'wood': ['#7a5236', '#5a3a2a', '#9a7a4a'],
    'prop': ['#8a6a44', '#e6dfcc', '#5a3a5a', '#3a5a4a', '#7a2a2a', '#2a3a5a'],
    'neon': ['#00f0ff', '#ff2fa0', '#b0ff3a', '#ffd23a', '#7affc8', '#c090ff'],
    'mask': ['#2a2a3a', '#7a1e24', '#e8e4d8', '#1e3a3a'],
    'flower': ['#ff5a7a', '#ffd23a', '#c090ff', '#f8f4ec'],
    'second': ['#e8e2d0', '#d8d2c0', '#f4f0f6', '#cfd2dc', '#2a2a36', '#8a7a60', '#5a4a3a', '#3a3a4a'],
    'boots': ['#4b3328', '#2a2228', '#3a2a22', '#5a3a2a', '#18181e', '#6a5a48'],
    # wardrobes: [tops], [bottoms], [accents] that go together, one per ambience word. Picked per NPC from the ambience
    # words its torso shares with the world, else the world's, else the torso's, else any (see npc_spec).
    'wardrobes': {
        'castle': [['#7a4a32', '#4a6a3a', '#3a4f7a', '#8a2f2f', '#b89a5a', '#5a4a6a', '#a8a090', '#3f6a6a', '#c8b890', '#6a3a4a'],
                   ['#3a3346', '#4a3a2a', '#2f3a2f', '#5a5248', '#2a2a36', '#6a5a40'],
                   ['#e2b23c', '#c8c8d0', '#b0242e', '#2a8a7a', '#e8e0c8', '#7a4ab0']],
        'silk': [['#e8e4d8', '#2a3a5a', '#8a2a2a', '#3a6a5a', '#c8a878', '#4a3a6a', '#1e1e28', '#a8c0c8', '#d8b0b0', '#5a7a3a'],
                 ['#2a3a4a', '#1e1e28', '#4a3a32', '#e0dccc', '#3a2a3a', '#2f4a3a'],
                 ['#2a8a7a', '#c8302e', '#d8b048', '#e8e4d8', '#3a5ab0', '#1a1a22']],
        'modern': [['#4a5a3a', '#2a2a36', '#c83a3a', '#3a6ab0', '#e8e4dc', '#e8b83a', '#6a4a8a', '#3a8a7a', '#8a8a92', '#d87a9a'],
                   ['#2e3a52', '#20202a', '#4a4640', '#6a7a8a', '#3a2a22', '#8a7a60'],
                   ['#c8c8c8', '#e8c040', '#e83a4a', '#3ac0e0', '#f0f0f0', '#2a2a2a']],
        'neon': [['#1a1a2a', '#2a2a40', '#3a1a4a', '#0e3a4a', '#4a4a56', '#e8e8f0', '#5a1a2a', '#1a3a2a', '#c8ccd8', '#2a1a1a'],
                 ['#16161e', '#22222e', '#3a3a46', '#101822', '#2a1a2e', '#4a4e5a'],
                 ['#ff2fa0', '#00f0ff', '#b0ff3a', '#ffd23a', '#ff6a2a', '#9a6aff']],
        'occult': [['#2e3448', '#3a2a3a', '#4a1e24', '#2a3a3a', '#d4d0c8', '#1e1a22', '#5a4a3a', '#3a3a52', '#6a2a4a', '#a8a090'],
                   ['#1e2230', '#2a2228', '#1a1a22', '#3a3230', '#2a2a3a', '#48404a'],
                   ['#b89a4a', '#7affc8', '#a82030', '#c8c8d8', '#8a5ad0', '#e8e0c8']],
        'noir': [['#26242c', '#a88a5a', '#4a4a52', '#3a3028', '#5a2a2a', '#2a3a4a', '#6a6258', '#1e2a22', '#8a8478', '#3a2a3a'],
                 ['#22202a', '#3a3a40', '#2a241e', '#4a4640', '#1a1a20', '#5a5248'],
                 ['#c82030', '#e8e2d0', '#c8a848', '#2a2420', '#8a9aa8', '#6a2a3a']],
        'manor': [['#f4f0f6', '#b0c8e0', '#e8b8c8', '#6a2a4a', '#2a4a6a', '#c8b070', '#4a6a4a', '#e8dcc0', '#8a5a7a', '#3a3a4a'],
                  ['#3a3a4a', '#e8e0d0', '#5a4a3a', '#2a2a36', '#7a8a9a', '#6a3a4a'],
                  ['#e86a9a', '#d8b048', '#f8f4ec', '#7a2a3a', '#5a8ab0', '#2a2a30']],
        'frontier': [['#a87a4a', '#7a2a22', '#4a5a6a', '#c8b890', '#3a3a32', '#8a8a6a', '#5a3a2a', '#b85a2a', '#e0d8c0', '#4a6a5a'],
                     ['#3a4a6a', '#4a3a2a', '#2a2a2a', '#6a5a40', '#8a7a5a', '#3a3028'],
                     ['#c8a848', '#b0242e', '#e8e0c8', '#2a2420', '#3a8a8a', '#c8c8d0']],
        'north': [['#5a4a3a', '#7a6a52', '#4a5a6a', '#6a3a2a', '#8a8a7a', '#3a4a3a', '#a89a80', '#5a6a7a', '#7a2a2a', '#c8c0a8'],
                  ['#3a3028', '#4a4640', '#2a2a30', '#5a5248', '#3a3a46', '#6a5a40'],
                  ['#c8a848', '#b0242e', '#e8e0c8', '#3a6a8a', '#8a9aa8', '#2a2420']],
        'scifi': [['#e8eaf0', '#3a4a6a', '#c8ccd8', '#2a2a36', '#4a6a8a', '#d86a2a', '#6a7a8a', '#1e3a5a', '#8a2a2a', '#3a6a5a'],
                  ['#2a2a36', '#3a3a46', '#4a5060', '#1e2230', '#6a7080', '#c8ccd8'],
                  ['#3ac0e0', '#e8c040', '#d8362e', '#7affc8', '#f0f0f0', '#ff8a2a']],
        'school': [['#1e2a4a', '#f4f0f6', '#2a2a36', '#3a4a6a', '#e8e4dc', '#6a2a3a', '#2f4a3a', '#c8b890', '#8a8a92', '#d87a9a'],
                   ['#1e2a4a', '#2a2a36', '#4a3a5a', '#3a3a46', '#6a5a7a', '#2e3a52'],
                   ['#c8302e', '#e8c040', '#3a6ab0', '#f0f0f0', '#2a8a7a', '#e86a9a']],
        'desert': [['#e8dcc0', '#c8a878', '#f4f0e0', '#a8502a', '#2a4a6a', '#6a2a3a', '#d8b048', '#3a6a5a', '#8a6a44', '#1e1e28'],
                   ['#e0d4b8', '#8a6a44', '#4a3a2a', '#c8b890', '#2a2a36', '#6a5a40'],
                   ['#d8b048', '#2a8a7a', '#c8302e', '#3a5ab0', '#f0ece0', '#7a3aa8']],
        'sea': [['#2a3a5a', '#e8e4dc', '#3a6a8a', '#8a2f2f', '#c8b890', '#4a5a6a', '#1e2a3a', '#a8c0c8', '#6a4a30', '#d8862a'],
                ['#2e3a52', '#e0dccc', '#4a4640', '#20202a', '#6a5a40', '#3a3a46'],
                ['#e8e0c8', '#c8a848', '#b0242e', '#2a2420', '#3ac0e0', '#c8c8d0']],
    },
    # faction livery: primary / secondary from 'livery', emblem + trim from 'livery_accent' (first with enough contrast)
    'livery': ['#a8242e', '#d84a2a', '#d8862a', '#c8a030', '#6a7a2a', '#2f7a3a', '#2a8a7a', '#1e6a7a', '#4a9ad8',
               '#2a4a9a', '#3a2f7a', '#7a3aa8', '#b03a8a', '#d87a9a', '#e8e4d8', '#1e1e28', '#7a7a86', '#6a4a30'],
    'livery_accent': ['#f0ece0', '#e8c040', '#16141c', '#d82a3a', '#3ad0e0', '#c8ccd8'],
    'livery_bottom': ['#2a2a36', '#3a3346', '#e0dccc', '#4a3a2a'],
}


# word families: a word inside a multi-word tag ("bow tie", "coat of mail") stays on the part only when the word
# is no single-word tag of another family (the bow of a bow tie is no weapon, the coat of mail no coat)
FAMILY = {'torso': 'wear', 'lower': 'wear', 'sleeves': 'wear', 'footwear': 'wear', 'armor': 'armor', 'cloak': 'wear',
          'headwear': 'head', 'facewear': 'head', 'hair': 'head', 'neck': 'trinket', 'emblem': 'trinket', 'prop': 'held',
          'back': 'held'}
ROLE_TAGS = {'guard', 'merchant', 'noble', 'thug', 'priest', 'scholar', 'servant', 'commoner', 'worker', 'smith', 'mage', 'healer',
             'hunter', 'performer', 'official', 'sailor', 'reporter', 'athlete', 'courier'}
RETAG = {'head/long': ['longface'], 'head/round': ['roundface'], 'head/broad': ['broadface'], 'head/square': ['square', 'squarejaw']}


def normalize(atlas):
    """The kit64 lanes write tags as players say them ("coat of mail", "bow tie", "ar-15"). The word reader matches
    single words, so each tag becomes: itself when it is one plain word; else its joined form ("bowtie") plus each
    of its words that is no stop / colour / person / body word and not a common (3+ parts) single-word tag of another
    family only (a role:
    each of its words that is a one-word role already: "holy knight" -> knight). Stop and colour words
    are never tags (a colour word binds to the tag after it). Armor parts all say 'armor', ink parts 'face'.
    Replaces atlas['parts'] with normalized copies; returns the atlas."""
    import wordread as WR
    from collections import Counter
    atlas['parts'] = {k: dict(p) for k, p in atlas['parts'].items()}      # never touch the kit's own records
    drop = set(STOP) | set(COLORS)
    generic = {'body', 'face', 'hand', 'hands', 'arm', 'arms', 'head', 'hair', 'eye', 'eyes', 'leg', 'legs', 'neck', 'back',
               'chest', 'foot', 'feet', 'skin', 'style', 'gear', 'set', 'piece', 'pair', 'wear'}   # where, not what
    person = set(GENDER) | set(PERSON) | {w for ln in _SYN.strip().splitlines() if ln.split(':')[0] in PERSON
                                          for w in ln.split(':')[1].split()}       # who, not what ("man-at-arms")
    generic |= person
    fam = lambda key: FAMILY.get(key.split('/')[0], key.split('/')[0])
    home, roles = {}, set()
    for key, p in atlas['parts'].items():
        for t in p.get('tags', ()) if key.split('/')[0] in FAMILY else ():     # skin art (ink, tattoo, mark) only borrows motifs
            if WR.tokenize(t) == [t]:
                home.setdefault(t, Counter())[fam(key)] += 1
        roles |= {r for r in p.get('roles', ()) if WR.tokenize(r) == [r]}

    def norm(ws, f=None):
        out = []
        for t in ws:
            toks = WR.tokenize(t)
            if toks == [t]:
                got = [t]
            else:
                j = ''.join(c for c in t.lower() if c.isalnum())
                got = ([j] if len(toks) > 1 and len(j) >= 3 else []) + \
                      [w for w in toks if w not in generic and (w in roles if f is None else w not in home or f in home[w] or max(home[w].values()) < 3)]
            out += [w for w in got if w not in drop and w not in out and len(w) >= 3]
        return out

    # who-words (a synonym of a role tag: fighter -> guard, wizard -> mage) are roles, never things: "a fighter's
    # build" must not read as an object, and a role word never names a part outright
    who = {w for ln in _SYN.strip().splitlines() if ln.split(':')[0] in ROLE_TAGS for w in ln.split(':')[1].split()} | ROLE_TAGS
    for key, p in atlas['parts'].items():
        tags = RETAG.get(key) or norm(p.get('tags', ()), fam(key))
        p['tags'] = [t for t in tags if t not in who]
        p['roles'] = norm(list(p.get('roles', ())) + [t for t in tags if t in who])
        if key.startswith('armor/') and 'armor' not in p['tags']:
            p['tags'].append('armor')
        if key.startswith('ink/') and 'face' not in p['tags']:
            p['tags'].append('face')
        p['at'] = [a for a in p.get('at', ()) if a != 'any']          # no ambience = at home anywhere
    return atlas


def build(atlas):
    """The complete vocab dict for this atlas (what gets written to npc/vocab.json)."""
    v = dict(V)
    amb = sorted(({a for p in atlas['parts'].values() for a in p.get('at', ())} | set(v['wardrobes'])) - {'any'})
    assert set(amb) <= set(v['wardrobes']) == set(v['fancy_pct']) and 'any' not in amb, amb
    assert all(set(a) <= set(v['wardrobes']) for a in v['lens'].values())
    import kit64_outfit                                   # the lower each dress / robe top is drawn to go with
    # armor from a person's own words only on a word no plain (non-armor) top carries: "an olive coat" is no armor
    plain = {t for k, p in atlas['parts'].items() if k.startswith('torso/') and p.get('kind') != 'armor' for t in p.get('tags', ())}
    v['need'] = dict(v['need'], armor=sorted({t for k, p in atlas['parts'].items() if k.startswith('armor/') for t in p['tags']} - plain))
    v['pairs'] = {t: l for t, l in kit64_outfit.PAIRS.items() if f'torso/{t}' in atlas['parts'] and f'lower/{l}' in atlas['parts']}
    v['ambience'] = amb
    # tag -> slot: the layer holding most of the tag's parts (ties: first in layer order), then the pure slot words
    count = {}
    for key, p in atlas['parts'].items():
        layer = key.split('/')[0]
        for t in p.get('tags', ()):
            count.setdefault(t, {}).setdefault(layer, 0)
            count[t][layer] += 1
    order = [l for l, _ in atlas['layers']]
    slot = {}
    for t, c in count.items():
        layer = max(c, key=lambda l: (c[l], -order.index(l)))
        if layer in LAYER_SLOT:
            slot[t] = LAYER_SLOT[layer]
    slot.update(SLOT_WORDS)
    v['slot'] = dict(sorted(slot.items()))
    # word reader, an NPC's own and role words only (wordread steps 6b, 6c). The things are the tags with a slot.
    # bound: "long" / "short" mean hair only next to a hair word ("long black hair", "hair cut short"; not "long legs")
    heads = sorted(t for t, sl in slot.items() if sl == 'h' and t not in ('long', 'short'))
    v['bound'] = {'long': heads, 'short': heads}
    # loose: a build word right before a thing describes the thing ("heavy coat", "tall boots", "a slim tie")
    v['loose'] = sorted(t for t, p in PERSON.items() if p[0] == 'build')
    tags = set(count) | set(amb) | set(COLORS) | set(PERSON) | set(SLOT_WORDS)
    tags |= {r for p in atlas['parts'].values() for r in p.get('roles', ())}
    v['tags'] = sorted(tags)
    syn, up = {}, {}
    for line in _SYN.strip().splitlines():
        tag, _, words = line.partition(':')
        tag = tag.strip()
        assert tag in tags, f'synonym target {tag!r} is not a tag'
        for w in words.split():
            assert w not in syn and w not in up and w not in STOP and len(w) >= 3, f'synonym {w!r} ({tag}) clashes'
            if w in tags:      # the word names parts of its own (katana, samurai, soldier): it stays itself AND also
                up[w] = tag    # means the wider tag, inserted right after it (npcgen.read)
            else:
                syn[w] = tag
    v['syn'] = dict(sorted(syn.items()))
    v['up'] = dict(sorted(up.items()))
    v['modifiers'] = sorted((set(v['modifiers']) | set(amb) | {w for w, t in v['up'].items() if t in amb}) & tags)
    assert not set(STOP) & tags, set(STOP) & tags
    import wordread
    dead = sorted(w for w in set(syn) | tags if w in wordread.STOP)        # the shared base tokenizer drops these first
    assert not dead, dead
    for role, names in v['emblem_for'].items():
        assert role in tags and all(f'emblem/{n}' in atlas['parts'] for n in names), role
    assert all(f'emblem/{n}' in atlas['parts'] for n in v['emblem_grim']) and set(v['no_layer']) <= tags
    return v
