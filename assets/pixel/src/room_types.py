"""Room TYPES for rooms.py: each type = a recipe that fills slots from the parts kit by tag query.

A slot spec is a space-separated list of tokens:
    tag          every kit part of the slot's kind carrying that tag          a+b   parts carrying BOTH tags
    some.part    one explicit part (any kind)                                 -     'nothing' is an option
Types are grouped by genre family; the keyword table (kw) + family drive rooms.backdrop_for().
The 24 stage.py ids are all type ids here (same names), so old saves' `backdrop:` values keep working.
"""
from room_kit import KIT, P, FAMILIES, GRADES, VIG
import room_kit_b, room_kit_c
from room_kit_c import BANNERS, EMBLEMS, FLAGS, BAY
from stage import STAGE_MS

GR = [None] + [[g_, 0, 0, 0] for g_ in GRADES if g_]
BAND_OK = ('floor', 'rug', 'fx', 'beam', 'grade', 'vig', 'hang')
RECIPES, TYPES = {}, []
ALIASES = dict(street='city_street', market_street='market', sect='sect_hall', dojo='training_hall', bar='tavern', inn='tavern', church='temple',
               prison='dungeon', jail='dungeon', harbor='docks', harbour='docks', port='docks', woods='forest', jungle='forest', lab='lab',
               laboratory='lab', clinic='hospital', station='train_station', club='nightclub', casino='nightclub', hq='corp_lobby', tower='watchtower',
               palace='castle_hall', keep='castle_hall', monastery='cliff_monastery', shrine='shrine_hall', tomb='crypt', mountain='mountain_pass',
               snow='snowfield', ruin='ruins', cemetery='graveyard', home='apartment', house='apartment', courtyard='sect_courtyard')

# faction palette contract (shared with the NPC sprite tinting): primary = seed % 16, trim = (seed >> 8) % 4
FACTION = {'primary': [[m, s] for m, s in (
    ('b02a34', '6e1a22'), ('2a4eb0', '1a2e6e'), ('2a8a56', '1a5434'), ('d0a030', '8a6a1c'), ('7a3ab0', '4a226e'), ('e07028', '94461a'),
    ('2a9aa8', '1a6068'), ('e8e4d8', '9a9688'), ('2c2c38', '16161e'), ('c84a8a', '802c58'), ('6a8a2a', '42561a'), ('8a5a34', '56361e'),
    ('4a6a8a', '2c4056'), ('a02a6a', '641a42'), ('3ab0d8', '226e88'), ('d8d040', '8a8426'))],
    'trim': ['dcb446', 'd0d4dc', 'f4f0e4', '24222c']}
WORLDS = [['wuxia', 'wuxia|xianxia|murim|cultivat|sect|jianghu|martial'], ['cyber', 'cyber|sci fi|scifi|space|neon|android|mecha|dystop|future'],
          ['horror', 'horror|gothic|haunt|vampire|zombie|eldritch|grimdark'],
          ['modern', 'crime|detective|mafia|mystery|romance|modern|noir|urban|regression|heist|police|school'],
          ['fantasy', 'fantasy|medieval|sword|kingdom|isekai|dungeon']]
DEFAULTS = dict(fantasy=['village', 'forest', 'mountain_pass', 'old_town', 'castle_gate', 'road', 'ruins'],
                wuxia=['sect_courtyard', 'bamboo_grove', 'east_village', 'cliff_monastery', 'mountain_gate', 'east_market'],
                modern=['city_street', 'park', 'alley', 'rooftop', 'apartment'], cyber=['cyber_street', 'cyber_alley', 'cyber_rooftop', 'corp_lobby'],
                horror=['graveyard', 'swamp', 'ruins', 'mansion', 'crypt'])


def Q(kind, spec, flip=0, dx=0, dy=0):
    out = []
    for tok in (spec or '').split():
        if tok == '-':
            if None not in out:
                out.append(None)
            continue
        if '.' in tok:
            assert tok in KIT, tok
            names = [tok]
        else:
            need = set(tok.split('+'))
            names = [n for n, p in KIT.items() if p['kind'] == kind and need <= p['tags']]
        for n in names:
            o = [n, flip, dx, dy]
            if o not in out:
                out.append(o)
    return out


def _slot(name, opts, **kw):
    return dict(name=name, pick=opts, **kw) if opts and any(opts) else None


def _faction(mode, banner=True):
    """banner pair + emblem (interiors) or a flag (exteriors). mode 'yes' = always flies one, 'opt' = owned places
    always + some unowned ones (by seed), None = only when a faction owns the place."""
    opt = dict(by='faction', optional=mode != 'yes', owned=not mode)
    if banner:
        return [_slot('banner', [[b, 2, 0, 0] for b in BANNERS], **opt),
                _slot('emblem', [[e, 2, 0, 0] for e in EMBLEMS], by='faction', needs='banner')]
    return [_slot('flag', [[f, 0, 0, 0] for f in FLAGS], **opt)]


def _reg(rid, fam, kw, layouts):
    assert rid not in RECIPES, rid
    ms = STAGE_MS.get(rid, 260)
    RECIPES[rid] = {'id': rid, 'ms': ms if isinstance(ms, list) else [ms] * 4, 'style': fam.split(),
                    'layouts': [[s for s in lay if s] for lay in layouts]}
    TYPES.append({'id': rid, 'kw': kw})


def I(rid, fam, kw, base, vig=45, banner='opt', **o):
    """Interior: wall | high | bigL bigR | tall or low | banners | floor rug | sideL sideR | lights | fx."""
    g = lambda k, d=None: o.get(k, base if d is None else d)
    wall, floor = Q('wall', g('wall')), Q('floor', g('floor'))
    assert wall and floor, (rid, 'needs wall + floor')
    big, side = g('big'), g('side')
    tall, high, low = Q('tall', g('tall')), Q('high', g('high')), Q('low', g('low'))
    head = [_slot('wall', wall)]
    bigs = [_slot('bigL', Q('big', big)), _slot('bigR', Q('big', o.get('bigR', big), 1), distinct='bigL')]
    tail = _faction(banner) + [
        _slot('wlight', Q('wlight', g('wlight') + ' -', 2)), _slot('floor', floor), _slot('rug', Q('rug', g('rug', '') and g('rug', '') + ' -')),
        _slot('sideL', Q('side', side + ' -')), _slot('sideR', Q('side', side + ' -', 1, 4), distinct='sideL'),
        _slot('hang', Q('hang', g('hang'))), _slot('beam', Q('beam', g('beam', '') and g('beam', '') + ' -')),
        _slot('fx', Q('fx', g('fx') + ' -')), _slot('grade', GR), _slot('vig', [[VIG[vig], 0, 0, 0]])]
    lays = []
    if high or low:
        lays.append(head + [_slot('high', high + [None] if high else None)] + bigs + [_slot('low', low + [None] if low else None)] + tail)
    if tall:
        lays.append(head + bigs + [_slot('tall', tall)] + tail)
        if high or low:
            lays.append(lays[-1])                                  # tall centrepieces weigh double: they define a room
    _reg(rid, fam, kw, lays)


def E(rid, fam, kw, base, sky, far, vig=35, flag='opt', **o):
    """Exterior: sky clouds | far (+sea deco) | mid | bays | vehicle | floor | boat | frame | sides | flag | fx."""
    g = lambda k, d='': o.get(k, d)
    floor = Q('floor', g('floor', base))
    assert floor, rid
    side = g('side', base)
    lay = [_slot('sky', Q('sky', sky) or Q('wall', sky)), _slot('clouds', Q('cloud', g('cloud', ' '.join(k for k in sky.split() if '.' not in k) + ' -'))), _slot('far', Q('far', far)),
           _slot('seadeco', Q('seadeco', g('seadeco') and g('seadeco') + ' -')), _slot('mid', Q('mid', g('mid'))), _slot('mid2', Q('mid2', g('mid2')))]
    if g('bays'):
        for i in range(4):
            lay.append(_slot(f'bay{i}', Q(f'bay{i}', g('bays'))))
    lay += [_slot('vehicle', Q('vehicle', g('vehicle') and g('vehicle') + ' -')), _slot('floor', floor), _slot('rug', Q('rug', g('rug') and g('rug') + ' -')),
            _slot('boat', Q('boat', g('boat'))), _slot('frame', Q('frame', g('frame')))]
    lay += [_slot('sideL', Q('side', side + ' -')), _slot('sideR', Q('side', side + ' -', 1, 4), distinct='sideL')]
    lay += _faction(flag, False)
    lay += [_slot('hang', Q('hang', g('hang'))), _slot('beam', Q('beam', g('beam') and g('beam') + ' -')), _slot('fx', Q('fx', g('fx', base) + ' -')),
            _slot('grade', GR), _slot('vig', [[VIG[vig], 0, 0, 0]])]
    _reg(rid, fam, kw, [lay])


# ======================================================================= the 24 stage.py ids first (most specific keywords first)
I('throne_room', 'fantasy horror', 'throne|throne room|audience chamber', 'noble', 55, 'yes',
  wall='drapes stone+castle', floor='stone+noble check+noble wood+noble', big='big.colonnade big.colonnade.dark big.colonnade.jade big.colonnade.rose big.niche.knight big.niche.winged big.armor big.archwin big.archwin.eve big.weaponwall',
  tall='throne', high='', low='', side='side.candelabra side.brazier side.urn side.statue side.armor side.shield', hang='light.glow.warm light.glow.cold light.chandelier light.chandelier.crystal',
  wlight='light.wall.torch light.wall.candle', rug='runner', fx='fx.motes.gold')
E('watchtower', 'fantasy', 'watchtower|tower|battlement|rampart|lookout|parapet', 'military', 'eve', 'valley peaks+fantasy sea+nautical far.pines far.plain.city', mid='parapet',
  frame='tower', floor='floor.tile.grey floor.tile.sand floor.tile.dark floor.tile.blue floor.wood.grey floor.wood.oak',
  side='side.barrels side.crates side.rack side.arrows side.sacks side.scope side.brazier side.beacon side.ballista side.shield', fx='fx.birds fx.birds.two fx.snowwind')
E('sect_courtyard', 'wuxia', 'courtyard|training ground|outer court|sect grounds|plaza', 'wuxia', 'day eve', 'karst peaks+wuxia', 30, 'yes', mid='secthall',
  floor='floor.tile.plaza floor.tile.pale floor.cobble.warm floor.tile.moss', frame='eaves trees+wuxia frame.curtains - -', rug='rug.mark.circle',
  side='side.incense side.statue.lion side.stonelantern side.plant.bonsai side.bamboo side.paperlantern side.rack.east side.dummy side.urn.blue', fx='fx.leaves.red fx.petals fx.mist.high')
I('temple', 'fantasy horror', 'temple|church|cathedral|chapel|sanctum|altar|abbey', 'temple', 45, 'opt',
  floor='stone+sacred stone+temple check+noble', big='big.colonnade big.colonnade.rose big.colonnade.jade big.niche.robed big.niche.winged big.pews big.archwin big.archwin.one big.stairs.stone',
  tall='altar idol+temple tall.stained', high='', low='', side='side.candelabra side.brazier side.urn side.statue side.incense', hang='sacred', wlight='light.wall.candle light.wall.torch',
  rug='runner+sacred', beam='beam.wide beam.cold', fx='fx.motes.pale fx.motes.gold')
I('castle_hall', 'fantasy', 'castle|keep|palace|fortress|citadel|great hall|hall|court', 'castle', 45, 'yes',
  wall='stone+castle', floor='stone+castle wood+noble', big='big.archwin big.archwin.eve big.archwin.one big.armor big.weaponwall big.niche.knight big.longtable big.maptable big.stairs.stone big.colonnade',
  tall='door+castle stairs hearth bigwindow+castle', high='trophy+castle picture+military', low='low.chest low.weapons low.bench low.bowls low.crates',
  side='side.rack side.shield side.armor side.brazier side.barrels side.statue side.candelabra', hang='castle', wlight='light.wall.torch', rug='runner+castle', beam='beam.two beam.right', fx='fx.motes.warm')
I('nightclub', 'modern cyber', 'nightclub|night club|club|disco|rave|dance floor|casino', 'club', 60, None,
  wall='club', floor='floor.dance floor.gloss.black floor.hex', big='big.speakers big.bar.neon big.booth big.stage.club big.jukebox big.vending.neon big.sofa.leather',
  tall='tall.djbooth', high='high.tech.neonbar high.win.neon', low='low.sofa low.console', side='side.holosign side.piano side.chair.red side.plant.palm', hang='light.spots light.spots.gold light.disco light.neon.pink',
  wlight='light.wall.neon', fx='fx.haze.club fx.sparkle')
I('tavern', 'fantasy', 'inn|tavern|bar|pub|saloon|alehouse|taproom|canteen', 'tavern', 60, 'opt',
  wall='tavern', floor='wood+tavern check+tavern dirt+tavern floor.tile.grey', rug='cozy+tavern', hang='tavern', wlight='light.wall.torch light.wall.candle', side='storage+tavern side.bench side.candelabra',
  tall='door+tavern', fx='fx.motes.warm fx.haze.warm')
E('ship_deck', 'fantasy', 'ship|deck|aboard|boat|galleon|vessel|ferry', 'ship', 'day eve grey', 'sea+ship', 30, 'yes', mid='shiprail', mid2='ship', floor='floor.wood.deck floor.wood.grey floor.wood.oak',
  side='side.barrels side.ropecoil side.anchor side.crates side.scope side.sacks', fx='fx.gulls fx.gulls.three fx.mist.sea')
E('docks', 'fantasy modern', 'dock|pier|harbor|harbour|port|wharf|quay|marina|jetty', 'nautical', 'eve grey day', 'far.sea.blue far.sea.teal far.sea.steel', seadeco='nautical', boat='nautical',
  floor='floor.wood.pier floor.wood.grey floor.wood.dark floor.tile.grey floor.tile.sand', side='side.crates side.barrels side.fishrack side.hoist side.sacks side.anchor side.bollard side.gullpost side.lamp side.stall.blue side.ropecoil',
  fx='fx.gulls fx.gulls.three fx.mist.sea')
I('police_station', 'modern', 'police|precinct|interrogation|sheriff|station house', 'police', 35, None,
  wall='police', floor='lino', big='big.cell big.policedesk big.cabinets big.officedesk.paper big.lockers big.door.office big.counter.bare', tall='door+police', high='high.pic.board high.win.blinds high.pic.clock high.pic.map high.tech.monitors',
  low='low.desk low.bench', side='side.cooler side.coatrack side.chair side.plant', hang='light.panels light.panels.flicker', wlight='', fx='')
E('train_station', 'modern', 'train|station|platform|railway|terminal', 'transit', 'wall.station wall.station.brick wall.station.night wall.station.green', '', 30, None, cloud='', mid='train+modern',
  floor='floor.platform floor.platform.dark floor.tile.walk floor.tile.grey', side='side.lamp side.bench side.pigeon side.kiosk side.cone',
  frame='big.ticket high.tech.board frame.girders frame.girders.blue -', hang='light.panels light.panels.flicker', fx='fx.steam.vent')
I('hospital', 'modern', 'hospital|clinic|infirmary|ward|medical|surgery', 'medical', 20, None,
  wall='medical+modern', floor='gloss+medical check+medical', big='big.bed.hospital big.door.ward big.labbench.open big.counter.bare big.shelf.jars big.lockers', tall='tall.optable tall.reception tall.door.lift',
  high='high.win.white high.pic.pair high.pic.clock', low='low.gurney low.bench', side='side.iv side.plant side.cooler side.canisters side.chair', hang='light.panels light.panels.flicker', wlight='', fx='')
I('library', 'fantasy modern', 'library|archive|bookshop|bookstore|scriptorium|study', 'study', 45, 'opt',
  wall='wall.planks.oak wall.planks.dark wall.damask.green wall.stone.wains', floor='wood+tavern wood+noble', big='big.bookshelf big.bookshelf.b big.bookshelf.ladder big.bookshelf.dark big.desk.study',
  tall='bigwindow+study tall.clock', high='picture+study', low='low.desk low.chest low.table', side='side.globe side.candelabra side.easel side.plant side.coatrack', hang='light.chandelier light.lantern light.orb.blue',
  wlight='light.wall.candle light.wall.lamp', rug='cozy+study', beam='beam.window beam.one', fx='fx.motes.pale')
I('office', 'modern', 'office|bureau|headquarters|agency|boardroom|registry|annex', 'office', 25, None,
  wall='office', floor='lino+office floor.wood.pale', big='big.officedesk big.officedesk.paper big.cabinets big.cabinets.board big.door.office big.sofa.green big.bookshelf.b big.lift',
  tall='tall.reception tall.door.lift', high='high.win.cityday high.win.white high.pic.clock high.pic.pair high.pic.landscape high.pic.map', low='low.desk low.sofa low.planter',
  side='side.plant side.plant.palm side.cooler side.coatrack side.chair side.globe', hang='light.panels', wlight='light.wall.lamp', beam='beam.wide', fx='')
I('apartment', 'modern', 'apartment|flat|bedroom|home|house|loft|condo|dorm|safehouse', 'home', 30, None,
  wall='home+modern', floor='wood+home lino+office', big='big.sofa big.sofa.green big.tv big.bed big.fridge big.bookshelf.b big.kitchen big.door.office', tall='tall.clock tall.door.wood',
  high='high.win.city high.win.cityday high.win.eve high.pic.pair high.pic.landscape high.pic.mirror', low='low.sofa low.table low.desk', side='side.plant side.plant.palm side.coatrack side.easel side.chair.red side.globe',
  hang='light.bulb light.panels light.chandelier', wlight='light.wall.lamp', rug='cozy+home', fx='')
E('rooftop', 'modern', 'roof|rooftop|skyline', 'roof', 'eve night', 'skyline+modern', 45, None, mid='roofrail', floor='floor.gravel floor.asphalt',
  side='side.watertower side.acunit side.antenna side.vent side.pigeon side.scope', fx='fx.steam.vent fx.birds.two')
I('alley', 'modern', 'alley|alleyway|backstreet|slum|gutter', 'alley', 70, None,
  wall='wall.brick.alley wall.concrete.dark wall.brick.red', floor='asphalt+modern', big='big.pipes big.door.steel big.containers big.crates.marked big.vending', tall='tall.door.exit tall.door.cell',
  high='high.tech.fan high.win.barred high.pic.board', low='low.dumpster low.crates low.spools', side='side.dumpster side.trash side.oildrum side.acunit side.cone side.crates.grey', hang='light.bulb light.bulb.cold',
  wlight='', rug='wet+alley', fx='fx.steam.vent')
E('village', 'fantasy', 'village|hamlet|town|farmstead|settlement', 'rustic', 'day eve', 'hills', 30, mid='village+rustic', floor='floor.dirt.road floor.grass.wide floor.cobble',
  side='side.well side.cart side.signpost side.bush.flowers side.barrels side.sacks side.bench side.stall', fx='fx.birds.two fx.leaves')
E('city_street', 'modern', 'street|road|avenue|boulevard|plaza|square|downtown|city|intersection', 'street', 'eve day grey', 'skyline+modern', bays='modern', vehicle='modern',
  floor='floor.tile.walk floor.tile.grey floor.cobble floor.road', side='side.lamp side.stall side.stall.green side.hydrant side.citytree side.kiosk side.bench side.cone', fx='fx.steam.vent fx.birds')
E('forest', 'fantasy', 'forest|wood|woods|grove|jungle|glade|thicket', 'forest', 'sky.mint sky.soft sky.pale sky.gold', 'forest', cloud='', frame='trees+forest', floor='ground+forest',
  side='side.ferns side.rock.moss side.stump side.log side.stonelantern side.signpost side.bush.flowers side.mushrooms.violet', beam='beam.two beam.one beam.right', fx='fx.leaves fx.fireflies fx.mist.low fx.petals')
E('mountain_pass', 'fantasy wuxia', 'mountain|pass|cliff|peak|ridge|canyon|valley|gorge|summit', 'peaks', 'day grey eve', 'peaks', 30, frame='cliffs frame.cavemouth', floor='floor.rock.path floor.snow.path floor.dirt',
  side='side.rock side.rock.snow side.signpost side.deadtree side.campfire side.stonelantern', fx='fx.snowwind fx.birds.two')
E('desert', 'fantasy', 'desert|dune|sand|wasteland|badlands', 'desert', 'sky.hot sky.day sky.gold sky.ember', 'dunes far.valley.dry far.plain.dust far.peaks.bare', 25, cloud='', mid='mid.dunes huts+desert - -', floor='floor.sand floor.sand.red',
  side='side.ruinpillars side.rock.sand side.cactus side.bones side.statue.obelisk side.urn side.tent', frame='columns trees+desert - - -', fx='fx.sand')
E('snowfield', 'fantasy', 'snowfield|tundra|glacier|ice field|arctic|frozen', 'snow', 'grey day', 'snowfar far.peaks.blue', 30, mid='treeline huts+snow - -', frame='frame.cavemouth.ice icicles - - -', floor='floor.snow floor.snow.path floor.ice',
  side='side.snowpine side.rock.snow side.snowman side.stalagmites.ice side.campfire', fx='fx.snowfall fx.snowwind')
I('cave', 'fantasy horror', 'cave|cavern|grotto|tunnel|lair|den|burrow', 'cave', 60, None,
  wall='wall.rock.violet wall.rock.grey wall.rock.hole wall.rock.hole.warm wall.rock.hole.night wall.rock.brown wall.rock.ember', floor='rockfloor', big='big.minecart big.crates big.web big.chains', tall='tall.tunnel.mine tall.shrine tall.well',
  high='', low='low.rubble low.bones low.chest', side='side.crystals side.crystals.red side.stalagmites side.mushrooms side.mushrooms.violet side.campfire side.bones side.rock', hang='light.lantern.dim light.orb.blue',
  wlight='light.wall.torch light.wall.crystal', rug='wet+cave', fx='fx.drip fx.bats fx.wisps')

# ======================================================================= fantasy / medieval
I('dungeon', 'fantasy horror', 'dungeon|prison|jail|gaol|cell|oubliette|torture|lockup|holding cell', 'dungeon', 70, None,
  wall='wall.stone.dark wall.stone.moss wall.crypt', floor='stone+dungeon dirt+dungeon', big='big.cell.dungeon big.chains big.chains.straw big.rack big.web big.stairs.stone', tall='tall.door.cell tall.door.gate tall.well',
  high='high.win.barred', low='low.bones low.rubble low.chest', side='side.bones side.barrels side.brazier side.rack', hang='light.lantern.dim light.chandelier.iron', wlight='light.wall.torch', rug='rug.mark.blood rug.mark.cracks',
  fx='fx.drip fx.bats')
I('crypt', 'horror fantasy', 'crypt|tomb|catacomb|mausoleum|ossuary|burial|sepulchre', 'crypt', 70, None,
  wall='crypt wall.stone.dark wall.temple.dark', floor='stone+dungeon stone+ruin', big='big.coffins big.coffins.shut big.web big.niche.robed big.darkaltar big.colonnade.dark big.stairs.stone big.bookshelf.dark',
  tall='tall.sarcophagus tall.sarcophagus.stone tall.altar.eye tall.throne.bone', high='high.trophy.skull high.win.barred high.pic.cross', low='low.coffin low.bones low.altar', side='side.bones side.candelabra side.tomb side.brazier.blue side.urn',
  hang='light.lantern.green light.orb.violet light.chandelier.iron', wlight='light.wall.candle light.wall.crystal', rug='rug.mark.rune rug.mark.blood rug.mark.cracks', fx='fx.wisps fx.bats fx.drip')
I('barracks', 'fantasy', 'barracks|garrison|guardhouse|guard post|armory|armoury|mess hall', 'military', 45, 'yes',
  wall='wall.stone.grey wall.stone.wains wall.planks.grey wall.timber.grey', floor='stone+military wood+tavern', big='big.bed.bunk big.weaponwall big.armor big.longtable big.maptable big.crates big.dummy big.stove',
  tall='tall.door.gate tall.door.wood tall.hearth', high='high.trophy.swords high.trophy.shield high.trophy.axes high.pic.map', low='low.weapons low.chest low.bench low.crates', side='side.rack side.shield side.arrows side.barrels side.armor side.dummy',
  hang='light.lantern light.chandelier.iron', wlight='light.wall.torch', fx='fx.motes.warm')
I('smithy', 'fantasy', 'smithy|forge|blacksmith|foundry|armorer|weaponsmith', 'forge', 60, None,
  wall='wall.stone.dark wall.brick.red wall.planks.dark wall.stone.grey', floor='floor.tile.dark floor.dirt floor.tile.grey', big='big.forge big.toolwall big.weaponwall big.crates big.kegs', bigR='big.toolwall big.weaponwall big.crates big.shelf.goods big.stove',
  tall='tall.door.wood', high='high.trophy.axes high.trophy.swords high.win.eve', low='low.anvil low.weapons low.barrels', side='side.rack side.barrels side.crates side.shield side.sacks', hang='light.lantern light.lantern.dim',
  wlight='light.wall.torch', fx='fx.embers.air fx.haze.warm')
I('shop', 'fantasy', 'shop|store|merchant|trading post|general store|boutique|pawn|emporium|stall', 'shop', 35, 'opt',
  wall='wall.timber wall.planks.oak wall.planks.pale wall.brick.red wall.plaster.white wall.greenhouse', floor='wood+tavern check+shop wood+shop', big='big.shelf.goods big.shelf.cloth big.shelf.jars big.counter big.crates big.kegs',
  tall='tall.door.wood', high='high.win.day high.win.eve high.pic.landscape', low='low.cart low.crates low.barrels low.chest low.table', side='side.sacks side.barrels side.crates side.urn side.plant side.stall', hang='light.lantern light.chandelier',
  wlight='light.wall.candle', rug='cozy', fx='fx.motes.warm')
I('wizard_lab', 'fantasy horror', 'alchemist|alchemy|wizard|mage tower|arcane|observatory|sorcerer|witch|enchant', 'magic', 55, 'opt',
  wall='wall.stone.grey wall.stone.dark wall.planks.dark wall.damask.green', floor='stone+dungeon wood+horror floor.tile.blue', big='big.alchemy big.cauldron big.cauldron.red big.bookshelf.ladder big.bookshelf.dark big.shelf.jars big.tank.violet big.desk.study',
  tall='tall.gate.violet tall.gate.blue tall.window.night', high='high.pic.map high.trophy.skull high.win.moon high.pic.mirror', low='low.altar low.chest low.desk', side='side.globe side.crystals side.candelabra side.mushrooms.violet side.scope side.brazier.blue',
  hang='magic', wlight='light.wall.crystal light.wall.candle', rug='rug.mark.rune', fx='fx.wisps fx.motes.pale')
I('mansion', 'modern horror fantasy', 'mansion|manor|estate|villa|parlor|parlour|drawing room|ballroom|residence', 'mansion', 45, 'opt',
  wall='mansion', floor='wood+mansion check+mansion', big='big.fireplace.marble big.fireplace.clock big.bookshelf big.sofa.leather big.sofa.green big.bed.poster big.armor big.stairs big.web big.archwin.eve big.archwin.night',
  tall='tall.door.double tall.clock tall.stairs.red tall.window.eve tall.window.night', high='picture+mansion high.win.moon', low='low.sofa low.chest low.table low.planter low.fountain', side='side.piano side.candelabra side.urn side.globe side.coatrack side.armor side.plant.dead side.chair.red',
  hang='light.chandelier.crystal light.chandelier', wlight='light.wall.candle light.wall.lamp', rug='cozy+mansion', fx='fx.motes.warm')
I('bedroom', 'fantasy', 'bedroom|bedchamber|chamber|quarters|dormitory|guest room|inn room', 'home', 45, None,
  wall='wall.planks.oak wall.timber wall.stone.wains wall.planks.red wall.plaster.white', floor='wood+tavern', big='big.bed big.bed.red big.bed.poster big.fireplace big.fireplace.brick big.stove big.bookshelf big.desk.study',
  tall='tall.door.wood', high='high.win.eve high.win.day high.win.moon high.pic.landscape high.pic.mirror', low='low.chest low.table low.desk', side='side.candelabra side.coatrack side.urn side.barrels', hang='light.lantern light.chandelier',
  wlight='light.wall.candle', rug='cozy', fx='fx.motes.warm')
I('cabin', 'fantasy horror', 'cabin|hut|cottage|lodge|shack|farmhouse|hovel', 'cabin', 55, None,
  wall='cabin wall.planks.grey', floor='wood+tavern dirt', big='big.fireplace.brick big.fireplace.clock big.stove big.bed big.bed.red big.kitchen big.toolwall big.hay big.kegs', tall='tall.hearth tall.door.wood',
  high='high.trophy.antlers high.win.grey high.win.eve high.trophy.fish high.win.moon', low='low.table low.chest low.barrels low.bench', side='side.sacks side.barrels side.crates side.campfire', hang='light.lantern light.lantern.dim',
  wlight='light.wall.candle', rug='cozy+tavern', fx='fx.motes.warm fx.haze.warm')
I('ship_cabin', 'fantasy', 'hold|below deck|galley|captain|brig|cargo hold|berth|bilge', 'ship', 60, 'opt',
  wall='wall.hull wall.hull.dark', floor='floor.wood.deck floor.wood.dark floor.wood.grey', big='big.hammocks big.cannon big.maptable big.kegs big.crates big.bed.bunk big.kitchen', tall='tall.door.wood tall.door.cell',
  high='high.win.port high.trophy.fish high.pic.map', low='low.barrels low.chest low.crates low.table', side='side.barrels side.ropecoil side.anchor side.crates side.sacks', hang='light.lantern light.lantern.dim', wlight='', fx='fx.motes.warm fx.drip')
I('mine', 'fantasy', 'mine|quarry|shaft|dig site|excavation|pit', 'mine', 65, None,
  wall='wall.rock.brown wall.rock.grey wall.rock.violet', floor='rockfloor floor.dirt', big='big.minecart big.crates big.toolwall big.pipes', tall='tall.tunnel.mine', high='', low='low.rubble low.crates low.spools',
  side='side.crystals side.stalagmites side.hoist side.crates side.barrels side.rock', hang='light.lantern.dim light.lantern', wlight='light.wall.torch light.wall.crystal', fx='fx.drip fx.motes.warm')
I('ice_cave', 'fantasy', 'ice cave|glacier cave|frozen cavern|frost', 'snow', 50, None,
  wall='wall.ice wall.ice.deep wall.ice.pale wall.ice.violet wall.rock.grey', floor='floor.ice floor.snow floor.snow.path floor.tile.blue',
  big='big.web big.crates big.chains big.stairs.stone', tall='tall.gate.blue tall.sarcophagus.stone tall.altar.moon tall.throne.silver', high='', low='low.rubble low.bones low.chest',
  side='side.stalagmites.ice side.crystals side.rock.snow side.brazier.blue side.bones', hang='light.orb.blue light.glow.cold', wlight='light.wall.crystal', fx='fx.drip fx.wisps')
I('sewer', 'modern cyber fantasy horror', 'sewer|drain|undercity|cistern|aqueduct|gutter', 'sewer', 70, None,
  wall='sewer wall.concrete.dark wall.tiles.grime wall.stone.moss', floor='sewer floor.grate floor.rock',
  big='big.outflow big.outflow.toxic big.outflow.rust big.outflow.blue big.pipes big.pipes.green big.door.steel big.generator big.lift.dark big.stairs.stone big.web big.chains',
  tall='tall.tunnel.sewer tall.door.exit tall.door.bulkhead', high='high.tech.fan high.win.barred', low='low.rubble low.bones low.spools',
  side='side.valve side.trash side.mushrooms side.bones side.oildrum', hang='light.lantern.green light.bulb.cold', wlight='', fx='fx.drip fx.drip.green fx.haze.green')
I('war_tent', 'fantasy', 'tent|war camp|command tent|yurt|encampment', 'camp', 50, 'yes',
  wall='camp', floor='floor.dirt floor.straw floor.sand', big='big.bedroll big.maptable big.crates big.bed.bunk big.stove big.weaponwall', tall='tall.throne.wood tall.hearth', high='high.pic.map high.trophy.shield high.trophy.skull',
  low='low.chest low.weapons low.table low.cushions', side='side.rack side.shield side.brazier side.barrels side.sacks side.armor', hang='light.lantern', wlight='', rug='rug.rect.persian rug.oval.red rug.rect.faction', fx='fx.motes.warm')
I('desert_tomb', 'fantasy horror', 'pyramid|burial chamber|pharaoh|sand tomb|ziggurat', 'tomb', 60, None,
  wall='tomb', floor='floor.tile.sand floor.sand floor.tile.dark', big='big.colonnade big.niche.robed big.coffins.shut big.crates big.stairs.stone big.web', tall='tall.sarcophagus tall.idol.stone tall.door.gate',
  high='', low='low.rubble low.bones low.chest low.bowls', side='side.urn side.statue.obelisk side.brazier side.bones side.ruinpillars', hang='light.lantern.dim light.orb.gold', wlight='light.wall.torch',
  rug='rug.mark.cracks rug.mark.rune', beam='beam.one', fx='fx.motes.gold fx.bats')

E('old_town', 'fantasy', 'old town|lane|cobbled|high street|quarter|district|town square|street', 'street', 'eve day grey', 'hills far.castle far.peaks.rose', bays='fantasy', vehicle='fantasy',
  floor='floor.cobble floor.cobble.warm floor.tile.grey', side='side.lamp.gas side.stall side.stall.green side.barrels side.bench side.well side.cart side.signpost', fx='fx.birds fx.birds.two')
E('market', 'fantasy wuxia', 'market|bazaar|marketplace|fair|souk', 'shop', 'day eve', 'hills far.castle far.plain.city', mid='market', frame='awnings', floor='floor.cobble floor.cobble.warm floor.dirt.road',
  side='side.stall side.stall.green side.stall.blue side.stall.faction side.cart side.sacks side.barrels side.crates', fx='fx.birds.two fx.leaves')
E('castle_gate', 'fantasy', 'gate|gatehouse|city wall|walls|drawbridge|bailey|outer ward', 'military', 'day eve grey', 'hills peaks+fantasy', 35, 'yes', mid='citywall', floor='floor.cobble floor.dirt.road floor.tile.grey',
  side='side.rack side.brazier side.barrels side.shield side.cart side.signpost side.ballista', fx='fx.birds fx.birds.two')
E('road', 'fantasy wuxia', 'road|trail|path|highway|crossroads|route|plains|fields|meadow', 'road', 'day eve grey', 'plain hills valley+fantasy', 30, mid='fence+rustic - -', floor='floor.dirt.road floor.grass.wide floor.grass.meadow',
  side='side.signpost side.rock side.well side.cart side.bush side.bush.flowers side.campfire side.stump', fx='fx.birds.two fx.leaves')
E('farm', 'fantasy', 'farm|ranch|orchard|pasture|barn|mill|homestead|vineyard', 'farm', 'day eve', 'far.hills.mill far.hills far.plain.grass', 30, mid='fence+farm village+rustic', floor='floor.dirt.road floor.grass.meadow floor.dirt',
  side='side.scarecrow side.cart side.well side.sacks side.bush.flowers side.barrels', fx='fx.birds.two fx.leaves')
E('camp', 'fantasy', 'camp|campsite|bivouac|caravan|outpost', 'camp', 'eve night day', 'far.forest.green far.forest.night far.plain.grass far.pines far.hills', 45, 'yes', mid='camp', floor='floor.dirt floor.grass.wide floor.grass.dark',
  side='side.campfire side.tent side.crates side.barrels side.rack side.log side.sacks', fx='fx.fireflies fx.leaves')
E('ruins', 'fantasy horror', 'ruin|ruins|remnant|fallen|ancient|abandoned|temple ruins', 'ruin', 'grey eve day', 'far.forest.mist far.forest.deep far.peaks.grey far.hills', mid='ruins+nature', frame='frame.columns.grey trees+forest',
  floor='floor.moss floor.grass.dark floor.tile.moss', side='side.statue.broken side.ruinpillars.grey side.rock.moss side.bush.dark side.ferns side.mushrooms', rug='rug.mark.cracks rug.mark.rune', fx='fx.mist.low fx.fireflies fx.crows')
E('graveyard', 'horror fantasy modern', 'graveyard|cemetery|burial ground|necropolis|boneyard', 'graves', 'night grey', 'graves far.pines.dark far.forest.night', 55, None, mid='graves', frame='trees+graves gate+graves', floor='floor.grass.dark floor.swamp floor.moss',
  side='side.tomb side.tomb.cross side.deadtree side.bones side.lamp.gas side.bush.dark', fx='fx.crows fx.mist.low fx.fireflies fx.bats')
E('swamp', 'horror fantasy', 'swamp|marsh|bog|fen|mire|bayou|wetland', 'swamp', 'grey night sky.mint', 'far.forest.night far.forest.mist far.forest.deep far.pines.dark', 50, cloud='', frame='trees+swamp', floor='floor.swamp floor.moss floor.grass.dark',
  side='side.log side.bush.dark side.rock.moss side.deadtree side.mushrooms side.ferns', rug='wet+cave', fx='fx.fireflies fx.mist.low fx.crows')
E('garden', 'fantasy modern wuxia', 'garden|gardens|courtyard garden|greenhouse|conservatory|hedge|maze|grounds', 'garden', 'day eve', 'far.castle far.hills far.forest.green', 30, mid='fence+garden', frame='trees+garden gate+garden -',
  floor='floor.grass.meadow floor.tile.pale floor.cobble.warm', side='side.statue side.bush.flowers side.bench side.stonelantern side.plant.bonsai side.urn side.citytree', fx='fx.petals fx.fireflies fx.birds.two')
E('beach', 'fantasy modern', 'beach|shore|coast|cove|lagoon|bay|island|seaside', 'nautical', 'day eve', 'far.sea.blue far.sea.teal', 25, seadeco='nautical', frame='trees+beach - -', floor='floor.sand.beach floor.sand',
  side='side.rock.sand side.anchor side.barrels side.crates side.campfire side.ropecoil side.log', fx='fx.gulls fx.gulls.three')
E('volcano', 'fantasy horror', 'volcano|lava|caldera|magma|inferno|hell|abyss', 'volcano', 'sky.ember sky.blood sky.smog', 'volcano far.peaks.dark', 50, cloud='',
  mid='mid.ruins mid.citywall.shut mid.torii.stone - - -', frame='cliffs+volcano frame.cliffs.red frame.cavemouth frame.arch frame.trees.dead -',
  floor='floor.lava floor.lava.veins floor.rock.brown floor.rock', side='side.crystals.red side.rock side.bones side.deadtree side.stalagmites side.campfire side.ruinpillars',
  fx='fx.ash fx.embers.air')
E('temple_steps', 'fantasy', 'temple steps|sanctuary|holy site|pilgrim|acropolis', 'sacred', 'day eve', 'peaks+fantasy hills far.valley', 30, mid='templestairs+sacred', floor='floor.tile.pale floor.tile.plaza', side='side.brazier side.statue side.urn side.bush.flowers side.candelabra', fx='fx.birds fx.petals')
E('desert_ruins', 'fantasy', 'oasis|desert ruins|sandstone|necropolis sands|caravanserai', 'desert', 'sky.hot sky.gold sky.ember', 'dunes far.peaks.bare', 25, cloud='', mid='templestairs+desert ruins+desert huts+desert camp+desert citywall+desert village+desert',
  frame='tower+desert columns trees+desert -', floor='floor.sand floor.sand.red floor.tile.sand', side='side.ruinpillars side.cactus side.statue.obelisk side.urn side.bones side.tent side.rock.sand', fx='fx.sand')
E('snow_village', 'fantasy', 'snow village|ice village|northern village|winter', 'snow', 'grey day eve', 'snowfar far.peaks.blue far.pines', 30, mid='village+snow huts+snow', floor='floor.snow.path floor.snow',
  side='side.snowpine side.snowman side.barrels side.rock.snow side.signpost side.campfire', frame='icicles tower+snow - -', fx='fx.snowfall fx.snowwind')
E('wasteland', 'cyber horror modern', 'wasteland|ruined city|dead zone|blight|scar|fallout|exclusion', 'wasteland', 'sky.toxic sky.smog sky.grey sky.blood', 'wasteland far.factory', 50, cloud='', mid='fence+industrial containers tanks - -',
  frame='frame.girders frame.cliffs.dark - - -', floor='floor.rock.brown floor.asphalt floor.dirt floor.gravel floor.sand.red',
  side='side.bones side.deadtree side.oildrum side.rock side.trash side.canisters', rug='rug.mark.cracks', fx='fx.ash fx.crows')

# ======================================================================= wuxia
I('sect_hall', 'wuxia', 'sect hall|main hall|ancestral hall|clan hall|great hall|hall|sect|clan|palace|pavilion hall', 'sect', 45, 'yes',
  wall='sect', floor='floor.tile.plaza floor.tile.dark floor.wood.red floor.tatami.dark floor.tile.pale', big='big.colonnade.red big.colonnade.faction big.masterseats big.screen.faction big.screen.mountain big.gong big.drum big.weaponwall.east big.offering',
  tall='tall.seat tall.seat.black tall.throne.faction tall.altar.faction tall.idol.jade', high='', low='', side='side.incense side.statue.lion side.urn.blue side.urn.faction side.paperlantern side.paperlantern.faction side.rack.east side.plant.bonsai',
  hang='light.paper.red light.paper.three light.paper.faction light.glow.warm', wlight='light.wall.red', rug='runner+sect rug.rect.faction rug.mark.circle', fx='fx.motes.gold')
I('training_hall', 'wuxia', 'training hall|dojo|martial hall|practice hall|drill hall|sparring', 'training', 40, 'yes',
  wall='wall.shoji.dark wall.shoji wall.planks.pale wall.lacquer.black wall.bamboo wall.bamboo.dry', floor='floor.wood.pale floor.tatami floor.tatami.dark floor.wood.red', big='big.dummy big.weaponwall.east big.drum big.gong big.screen.crane big.colonnade.red',
  tall='tall.door.slide tall.seat', high='high.pic.scroll high.pic.yinyang high.trophy.shield', low='low.weapons low.cushions low.bench', side='side.rack.east side.dummy side.arrows side.paperlantern side.urn.blue',
  hang='light.paper.red light.paper.white light.paper.three', wlight='light.wall.red', rug='rug.mark.circle rug.rect.east', fx='fx.motes.pale')
I('teahouse', 'wuxia', 'teahouse|tea house|tea room|wine house|restaurant|inn|tavern|eatery', 'tea', 45, 'opt',
  wall='tea wall.planks.red', floor='floor.tatami floor.wood.pale floor.wood.red floor.tile.plaza', big='big.teatable big.screen.mountain big.screen.crane big.kitchen big.longtable big.kegs big.stairs big.shelf.jars',
  tall='tall.door.slide tall.door.moon', high='high.pic.scroll high.pic.ink high.win.round', low='low.tea low.cushions low.table low.bench', side='side.plant.bonsai side.urn.blue side.paperlantern side.bamboo side.barrels',
  hang='light.paper.red light.paper.three light.paper.white', wlight='light.wall.red', rug='rug.rect.east', fx='fx.motes.warm fx.haze.warm')
I('medicine_hall', 'wuxia', 'medicine hall|pill hall|alchemy hall|herb|apothecary|healer|physician', 'wuxia', 40, 'opt',
  wall='wall.shoji wall.planks.pale wall.lacquer.jade wall.bamboo', floor='floor.wood.pale floor.tatami floor.tile.plaza', big='big.medcabinet big.shelf.jars big.alchemy big.cauldron big.bed.red big.teatable big.counter',
  tall='tall.door.slide tall.idol.jade', high='high.pic.scroll high.pic.ink high.win.round high.pic.yinyang', low='low.tea low.incense low.cushions low.table', side='side.incense side.urn.blue side.plant.bonsai side.sacks side.bamboo',
  hang='light.paper.white light.paper.red light.orb.gold', wlight='light.wall.red', rug='rug.rect.east', fx='fx.motes.pale fx.haze.warm')
I('shrine_hall', 'wuxia', 'shrine|ancestral|temple|monastery|sanctum|prayer|meditation', 'wuxia', 50, 'opt',
  wall='wall.temple.jade wall.lacquer.red wall.lacquer.jade wall.shoji.dark wall.temple.warm', floor='floor.tile.plaza floor.tile.pale floor.tatami.dark floor.wood.red', big='big.offering big.gong big.colonnade.red big.colonnade.jade big.screen.mountain big.drum',
  tall='tall.idol.gold tall.idol.jade tall.shrine tall.altar.faction', high='', low='', side='side.incense side.statue.lion side.stonelantern side.urn.blue side.candelabra side.paperlantern',
  hang='light.paper.white light.orb.gold light.glow.warm light.paper.red', wlight='light.wall.red light.wall.candle', rug='runner+wuxia rug.mark.circle', beam='beam.wide', fx='fx.motes.gold')
I('scripture_pavilion', 'wuxia', 'scripture|library|archive|pavilion|study|records|manual', 'wuxia', 45, 'opt',
  wall='wall.shoji wall.shoji.dark wall.lacquer.jade wall.planks.red', floor='floor.wood.red floor.wood.pale floor.tatami', big='big.bookshelf big.bookshelf.b big.bookshelf.ladder big.screen.crane big.desk.study big.medcabinet',
  tall='tall.door.moon tall.door.slide tall.window.day', high='high.pic.scroll high.pic.ink high.win.round high.pic.yinyang', low='low.tea low.desk low.cushions', side='side.urn.blue side.plant.bonsai side.globe side.paperlantern side.candelabra',
  hang='light.paper.white light.paper.red light.orb.gold', wlight='light.wall.red', rug='rug.rect.east', beam='beam.window beam.one', fx='fx.motes.pale')
E('bamboo_grove', 'wuxia', 'bamboo|bamboo grove|bamboo forest', 'wuxia', 'sky.mint sky.pale sky.soft sky.fog', 'karst far.forest.green far.forest.mist far.forest.gold', cloud='', frame='bamboo', mid='fence+wuxia torii - - -',
  floor='floor.leaves floor.grass.path floor.moss floor.dirt', side='side.bamboo side.stonelantern side.rock.moss side.incense side.statue.lion side.stump', beam='beam.two beam.one beam.right', fx='fx.leaves fx.mist.low fx.fireflies fx.petals')
E('cliff_monastery', 'wuxia', 'monastery|cliff|mountain temple|peak|summit hall|cloud', 'wuxia', 'day eve grey', 'karst', 30, 'yes', mid='pagoda templestairs+sacred secthall', frame='eaves cliffs trees+wuxia', floor='floor.tile.plaza floor.tile.moss floor.cobble.warm floor.rock.path',
  side='side.incense side.statue.lion side.stonelantern side.rock side.plant.bonsai side.paperlantern', fx='fx.mist.high fx.leaves.red fx.birds.two fx.petals')
E('mountain_gate', 'wuxia', 'mountain gate|sect gate|gate|entrance|stairway|thousand steps', 'wuxia', 'day eve grey', 'karst peaks+wuxia', 30, 'yes', mid='torii', frame='gate+wuxia trees+wuxia', floor='floor.tile.plaza floor.cobble.warm floor.rock.path floor.leaves',
  side='side.statue.lion side.stonelantern side.rock.moss side.bamboo side.paperlantern.faction side.rack.east', fx='fx.mist.high fx.leaves.red fx.petals')
E('east_market', 'wuxia', 'market|bazaar|street|city|town|capital|square|avenue|district', 'wuxia', 'day eve', 'far.karst far.hills.autumn far.terraces far.peaks.grey', bays='wuxia', vehicle='wuxia', frame='frame.gate.paifang frame.awnings.gold -',
  floor='floor.cobble.warm floor.tile.plaza floor.cobble', side='side.stall.blue side.stall side.stall.faction side.paperlantern side.cart side.barrels side.sacks side.statue.lion', hang='', fx='fx.petals fx.birds.two fx.leaves.red')
E('east_village', 'wuxia', 'village|hamlet|settlement|farm|countryside|rice|terrace', 'wuxia', 'day eve', 'terraces far.hills.autumn far.karst', 30, mid='village+wuxia', floor='floor.dirt.road floor.grass.wide floor.cobble.warm',
  side='side.well side.cart side.bamboo side.stonelantern side.sacks side.signpost side.scarecrow', frame='trees+wuxia - -', fx='fx.birds.two fx.leaves.red fx.petals')
E('lakeside', 'wuxia fantasy', 'lake|lakeside|river|riverside|pond|waterfall|canal|ferry crossing|spring', 'wuxia', 'day eve grey', 'far.sea.teal far.sea.blue far.sea.steel', 30, seadeco='seadeco.junk seadeco.island seadeco.cliffs', mid='fence+wuxia fence+garden - -',
  frame='frame.trees.willow frame.trees.blossom frame.eaves -', floor='floor.tile.plaza floor.wood.pier floor.grass.meadow floor.cobble.warm floor.water.canal',
  side='side.stonelantern side.bamboo side.rock.moss side.bench side.plant.bonsai side.ropecoil', fx='fx.mist.sea fx.petals fx.gulls fx.fireflies')

# ======================================================================= modern
I('diner', 'modern', 'diner|cafe|coffee|restaurant|cafeteria|bistro|eatery|noodle', 'diner', 30, None,
  wall='wall.twotone.cream wall.brick.loft wall.plaster.white wall.tiles.green wall.plaster.tan', floor='check wood+shop', big='big.booth big.booth.teal big.jukebox big.fridge big.counter big.kitchen big.bar.dark big.vending',
  tall='tall.door.lift tall.clock', high='high.tech.neonbar high.win.cityday high.win.city high.pic.clock high.pic.pair', low='low.sofa low.table low.bench', side='side.plant side.chair.red side.coatrack side.kiosk side.cooler',
  hang='light.panels light.bulb light.neon.pink', wlight='light.wall.lamp light.wall.neon', fx='')
I('school', 'modern', 'school|classroom|academy|university|lecture|college|campus', 'school', 25, None,
  wall='school', floor='lino wood+home', big='big.blackboard big.lockers big.bookshelf.b big.cabinets.board big.door.office big.labbench.open', tall='tall.clock tall.door.lift',
  high='high.win.white high.pic.clock high.pic.map high.pic.pair', low='low.desk low.bench', side='side.globe side.chair side.cooler side.easel side.plant', hang='light.panels', wlight='', beam='beam.wide', fx='')
I('lab', 'modern cyber', 'lab|laboratory|research|biolab|clean room|test chamber|cryo|specimen', 'lab', 25, None,
  wall='lab', floor='gloss+lab floor.hex floor.tile.blue', big='big.labbench big.labbench.open big.tank big.cryo big.racks big.shelf.jars big.console big.morgue big.lockers.grey', tall='tall.optable tall.door.bulkhead tall.reactor tall.holotable',
  high='high.tech.hex high.tech.monitors high.win.white', low='low.console low.gurney', side='side.canisters side.terminal.amber side.robot side.iv side.cooler', hang='light.panels.cyan light.panels light.alarm', wlight='light.wall.crystal', fx='fx.scan')
I('morgue', 'modern horror', 'morgue|autopsy|mortuary|coroner|cold room', 'medical', 50, None,
  wall='wall.tiles.grime wall.tiles.white wall.twotone.mint wall.concrete.dark', floor='gloss+medical check+medical floor.tile.lino', big='big.morgue big.labbench.open big.shelf.jars big.door.steel big.lockers.grey big.counter.bare', tall='tall.optable tall.door.lift',
  high='high.pic.clock high.tech.fan high.win.barred', low='low.gurney low.coffin', side='side.iv side.canisters side.cooler side.chair', hang='light.panels.flicker light.bulb.cold', wlight='', rug='rug.mark.blood', fx='fx.drip')
I('warehouse', 'modern cyber', 'warehouse|storage|depot|storehouse|stockroom|cargo|hangar|container', 'storage', 55, None,
  wall='wall.concrete wall.concrete.stripe wall.metal.rust wall.brick.alley wall.metal.grey', floor='floor.tile.lino floor.asphalt floor.grate', big='big.containers big.crates.marked big.crates big.pipes big.generator big.door.steel big.lockers.grey big.workbench',
  tall='tall.door.vault tall.door.bulkhead tall.door.exit', high='high.tech.fan high.tech.eye high.win.barred', low='low.spools low.crates low.dumpster', side='side.crates.grey side.canisters side.cone side.oildrum side.hoist side.barrels',
  hang='light.bulb light.bulb.cold light.neon.amber', wlight='', rug='rug.mark.hazard', beam='beam.cold', fx='fx.motes.pale fx.steam.vent')
I('garage', 'modern', 'garage|workshop|parking|auto shop|chop shop|mechanic|body shop', 'garage', 45, None,
  wall='garage wall.brick.alley', floor='floor.tile.lino floor.asphalt', big='big.workbench big.tires big.toolwall big.lockers.grey big.generator big.door.steel big.crates.marked', tall='tall.door.exit tall.door.vault',
  high='high.tech.fan high.pic.board high.pic.clock', low='low.spools low.crates', side='side.cone side.canisters side.crates.grey side.oildrum side.chair', hang='light.bulb light.panels.flicker', wlight='', rug='rug.mark.hazard', fx='fx.sparks')
I('corp_lobby', 'modern cyber', 'lobby|corp|corporate|tower|headquarters|hq|atrium|reception|plaza tower|bank', 'corp', 30, 'yes',
  wall='corp', floor='gloss+corp floor.tile.carpet check+noble', big='big.lift big.lift.dark big.sofa.leather big.holo big.officedesk big.vending.neon', tall='tall.reception tall.reception.dark tall.door.lift tall.door.vault tall.holotable.amber',
  high='', low='', side='side.plant.palm side.plant side.citytree side.terminal side.holosign.cyan side.robot', hang='light.panels light.panels.cyan light.chandelier.crystal', wlight='light.wall.lamp', beam='beam.wide', fx='fx.motes.pale')
I('guild_hall', 'fantasy modern', 'guild|guildhall|guild hall|union hall|clubhouse|meeting hall|common room|mess hall', 'guild', 40, 'yes',
  wall='wall.planks.oak wall.timber wall.brick.loft wall.plaster.tan wall.twotone.cream wall.stone.wains', floor='floor.wood.oak floor.wood.dark floor.wood.pale floor.tile.grey',
  big='big.questboard big.longtable big.weaponwall big.lockers.grey big.maptable big.cabinets.board big.bookshelf big.stairs big.fireplace.brick big.kitchen',
  tall='tall.door.double tall.door.wood tall.hearth tall.stairs tall.clock', high='high.pic.board high.pic.map high.trophy.shield high.trophy.swords high.pic.clock high.trophy.antlers',
  low='low.bench low.table low.crates low.chest', side='side.rack side.bench side.barrels side.plant side.coatrack side.shield side.crates side.dummy',
  hang='light.chandelier.iron light.lantern light.bulb light.panels', wlight='light.wall.lamp light.wall.torch', rug='rug.carpet.thin rug.rect.navy', beam='beam.two', fx='fx.motes.warm')
I('penthouse', 'modern cyber', 'penthouse|suite|hotel|loft|luxury|vip', 'home', 35, None,
  wall='wall.glass.dusk wall.glass.neon wall.damask.blue wall.brick.loft', floor='gloss+noble wood+noble floor.tile.carpet', big='big.sofa.leather big.bed.poster big.bar.dark big.tv big.bookshelf.b big.fireplace.marble',
  tall='tall.door.lift tall.door.double', high='high.pic.landscape high.pic.mirror high.win.city', low='low.sofa low.planter low.table low.fountain', side='side.piano side.plant.palm side.chair.red side.easel side.globe', hang='light.chandelier.crystal light.spots.gold',
  wlight='light.wall.lamp', rug='cozy+noble', fx='')
I('bunker', 'modern cyber horror', 'bunker|shelter|vault|silo|safehouse|hideout|base|command post|war room', 'military', 55, 'opt',
  wall='wall.concrete wall.concrete.dark wall.twotone.olive wall.metal.grey wall.metal.hazard', floor='floor.grate floor.tile.lino floor.tile.dark', big='big.bed.bunk big.console.amber big.lockers.grey big.generator big.crates.marked big.maptable big.pipes',
  tall='tall.door.vault tall.door.bulkhead tall.holotable', high='high.tech.monitors high.pic.map high.tech.fan high.tech.eye', low='low.console low.weapons low.crates', side='side.canisters side.terminal.amber side.crates.grey side.rack side.cooler',
  hang='light.alarm light.bulb.cold light.panels.flicker', wlight='', rug='rug.mark.hazard', fx='fx.scan.red')
E('subway', 'modern cyber', 'subway|metro|underground station|tube', 'transit', 'wall.tiles.green wall.tiles.grime wall.concrete.stripe wall.metal.grey', '', 45, None, cloud='', mid='train', floor='floor.platform.dark floor.platform',
  side='side.kiosk side.bench side.trash side.cone side.pigeon side.terminal', frame='big.ticket high.tech.board - -', hang='light.panels.flicker light.panels light.neon.amber', fx='fx.steam.vent')
E('park', 'modern', 'park|green|commons|playground|promenade|riverside walk', 'garden', 'day eve', 'skyline+modern', 30, mid='fence+garden fence+modern - -', frame='frame.trees.oak frame.trees.autumn frame.trees.blossom -',
  floor='floor.grass.meadow floor.grass.wide floor.tile.walk', side='side.bench side.lamp side.citytree side.bush.flowers side.kiosk side.pigeon side.hydrant', fx='fx.birds.two fx.leaves fx.petals')
E('harbor_yard', 'modern cyber', 'container yard|shipyard|freight|cargo port|dockyard|terminal', 'industrial', 'eve grey night', 'far.sea.steel far.sea.blue far.factory', 45, None, mid='containers warehouses', frame='girders - -',
  floor='floor.asphalt floor.tile.lino floor.wood.pier', side='side.crates.grey side.hoist side.cone side.oildrum side.canisters side.bollard side.lamp', fx='fx.gulls fx.steam.vent fx.mist.sea')
E('factory_yard', 'modern cyber horror', 'factory|plant|refinery|industrial|smelter|mill|power station|works', 'industrial', 'sky.smog sky.grey sky.toxic sky.eve', 'factory far.skyline.dusk far.skyline.night', 50, None,
  mid='tanks fence+industrial containers warehouses', frame='girders frame.girders.blue -',
  floor='floor.asphalt floor.gravel floor.grate', side='side.valve side.canisters side.oildrum side.cone side.crates.grey side.vent', rug='rug.mark.hazard', fx='fx.steam.vent fx.ash')

# ======================================================================= cyber / scifi
E('cyber_alley', 'cyber', 'alley|alleyway|backstreet|slum|gutter|undercity|black market', 'cyber', 'night', 'nightcity+cyber', 60, 'opt', cloud='', frame='neonwalls', mid='fence+cyber containers+cyber - -', floor='floor.asphalt.neon floor.grate floor.grate.glow floor.hex floor.platform.dark',
  side='side.trash side.oildrum side.terminal side.holosign side.holosign.cyan side.cables side.robot side.crates.grey side.lamp.neon', rug='wet+cyber', fx='fx.steam.vent fx.sparks fx.scan')
E('cyber_street', 'cyber', 'street|road|avenue|boulevard|plaza|square|downtown|city|district|market|strip|sector', 'cyber', 'night', 'nightcity+cyber', 50, 'opt', cloud='', bays='cyber', vehicle='cyber', floor='floor.asphalt.neon floor.hex floor.platform.dark floor.tile.dark',
  side='side.lamp.neon side.holosign side.holosign.cyan side.terminal side.robot side.trash side.kiosk side.stall.faction', fx='fx.steam.vent fx.scan fx.sparks')
E('cyber_rooftop', 'cyber', 'roof|rooftop|skyline|landing pad|helipad', 'cyber', 'night', 'nightcity', 50, 'opt', cloud='', mid='roofrail fence+cyber', floor='floor.gravel floor.grate.glow floor.hex',
  side='side.antenna side.acunit side.vent side.cables side.holosign side.robot side.watertower', fx='fx.steam.vent fx.sparks fx.scan')
I('server_room', 'cyber modern', 'server|data center|datacenter|mainframe|data vault|net|core|node', 'server', 50, None,
  wall='server wall.metal.dark', floor='floor.hex floor.grate floor.gloss.black floor.hex.red', big='big.racks big.racks.red big.console big.lockers.grey big.pipes big.generator', tall='tall.door.bulkhead tall.holotable tall.reactor',
  high='high.tech.hex high.tech.monitors high.tech.eye', low='low.console low.spools', side='side.cables side.terminal side.robot side.canisters', hang='light.neon.cyan light.alarm light.panels.cyan', wlight='light.wall.neon', fx='fx.scan fx.scan.red fx.sparks')
I('cyber_clinic', 'cyber', 'ripperdoc|clinic|cyber clinic|chop doc|med bay|medbay|infirmary|hospital|surgery', 'cyber', 45, None,
  wall='wall.metal.white wall.tiles.blue wall.tiles.grime wall.metal.dark', floor='floor.gloss.white floor.hex floor.gloss.mint', big='big.cryo big.tank big.labbench big.bed.hospital big.shelf.jars big.console big.morgue', tall='tall.optable tall.door.bulkhead',
  high='high.tech.hex high.tech.monitors high.tech.neonsign', low='low.gurney low.console', side='side.iv side.canisters side.robot side.terminal side.cables', hang='light.panels.cyan light.neon.pink light.panels.flicker', wlight='light.wall.neon', rug='rug.mark.blood', fx='fx.scan')
I('ship_bridge', 'cyber', 'bridge|cockpit|command deck|starship|spaceship|space station|orbital|flagship', 'ship-scifi', 40, 'opt',
  wall='ship-scifi wall.glass.neon', floor='ship-scifi', big='big.console big.console.amber big.cryo big.racks big.lockers.grey', tall='tall.holotable tall.door.bulkhead tall.gate.blue tall.throne.silver',
  high='high.tech.hex high.tech.monitors', low='low.console', side='side.terminal side.robot side.terminal.amber side.canisters', hang='light.panels.cyan light.neon.cyan light.alarm', wlight='light.wall.crystal', fx='fx.scan')
I('ship_corridor', 'cyber', 'corridor|airlock|engine room|engineering|reactor|hangar|bay|deck|maintenance', 'tech', 50, None,
  wall='wall.metal.blue wall.metal.grey wall.metal.hazard wall.metal.dark wall.metal.rust', floor='floor.grate floor.grate.glow floor.hex floor.platform.dark', big='big.pipes big.lockers.grey big.generator big.console.amber big.crates.marked big.containers big.lift.dark',
  tall='tall.door.bulkhead tall.reactor tall.reactor.amber tall.door.vault', high='high.tech.fan high.tech.eye high.tech.hex', low='low.console low.spools low.crates', side='side.canisters side.valve side.cables side.crates.grey side.robot',
  hang='light.alarm light.neon.amber light.panels.cyan', wlight='', rug='rug.mark.hazard', fx='fx.sparks fx.steam.vent fx.scan.red')
I('cyber_bar', 'cyber', 'bar|pub|lounge|speakeasy|tavern|inn|den|parlor|arcade|noodle', 'cyber', 60, 'opt',
  wall='wall.led wall.metal.dark wall.brick.loft wall.glass.neon wall.concrete.dark', floor='floor.gloss.black floor.hex floor.dance floor.hex.red', big='big.bar.neon big.booth big.vending.neon big.holo big.holo.pink big.jukebox big.speakers',
  tall='tall.djbooth tall.door.bulkhead', high='high.tech.neonbar high.tech.neonsign high.win.neon high.tech.monitors', low='low.sofa low.console', side='side.holosign side.terminal side.robot side.chair.red side.plant.palm',
  hang='light.neon.pink light.neon.cyan light.spots', wlight='light.wall.neon', fx='fx.haze.club fx.scan')




# ======================================================================= generic recipes added for the kind table
I('gym', 'modern', 'gym|gymnasium|fitness|boxing|ring', 'training', 30, None,
  wall='wall.brick.loft wall.concrete wall.plaster.white wall.twotone.grey wall.twotone.blue wall.planks.pale', floor='floor.wood.pale floor.tile.lino floor.gloss.mint floor.wood.oak',
  big='big.lockers big.lockers.grey big.dummy big.vending big.cabinets.board big.speakers big.stairs', tall='tall.door.exit tall.window.day tall.clock',
  high='high.pic.board high.pic.clock high.win.day high.tech.fan high.win.blinds', low='low.bench low.crates', side='side.dummy side.cooler side.bench side.chair side.coatrack',
  hang='light.panels light.bulb light.panels.flicker', wlight='', rug='rug.mark.circle', fx='fx.motes.pale')
I('corridor', 'modern fantasy', 'corridor|hallway|passage|landing|stairwell', 'home', 40, None,
  wall='wall.plaster.tan wall.plaster.white wall.twotone.cream wall.twotone.grey wall.planks.oak wall.stone.grey wall.brick.loft wall.damask.faded', floor='floor.tile.carpet floor.tile.lino floor.wood.oak floor.tile.grey floor.wood.dark',
  big='big.door.office big.door.ward big.door.steel big.lockers.grey big.cabinets big.stairs big.archwin.one', tall='tall.door.wood tall.door.exit tall.window.day tall.door.lift tall.stairs tall.window.eve',
  high='high.pic.board high.pic.clock high.win.day high.pic.landscape high.pic.pair', low='low.bench low.planter', side='side.plant side.cooler side.coatrack side.chair side.trash',
  hang='light.panels light.bulb light.lantern light.bulb.cold', wlight='light.wall.lamp', rug='rug.carpet.thin', fx='fx.motes.pale')
E('tower_base', 'fantasy modern', 'tower base|tower gate|tower entrance|tower foot|spire|great tower|dungeon tower', 'tower', 'eve day grey night',
  'skyline+modern hills peaks+fantasy far.plain.city far.castle', 40, 'opt', mid='towerbase',
  floor='floor.cobble floor.tile.plaza floor.tile.grey floor.tile.walk floor.cobble.warm', rug='rug.mark.rune rug.mark.circle',
  side='side.lamp side.lamp.gas side.bollard side.signpost side.brazier side.statue.obelisk side.crystals side.bench side.kiosk', fx='fx.birds fx.motes.pale fx.mist.low')
E('arena', 'fantasy wuxia', 'arena|colosseum|coliseum|tournament|stadium', 'military', 'day eve', 'hills peaks far.plain.city far.castle', 35, 'yes',
  mid='parapet citywall', frame='frame.columns frame.columns.grey frame.turrets frame.arch frame.awnings', floor='floor.sand floor.dirt floor.tile.plaza floor.tile.sand floor.sand.red', rug='rug.mark.circle rug.mark.blood',
  side='side.rack side.dummy side.brazier side.shield side.arrows side.bench side.rack.east', fx='fx.sand fx.birds fx.embers.air')
E('bridge', 'fantasy modern wuxia', 'bridge|causeway|viaduct|crossing|overpass', 'street', 'day eve grey night', 'far.sea.blue far.sea.teal far.sea.steel far.skyline.dusk far.skyline.day far.valley far.hills far.karst', 35,
  seadeco='nautical', mid='mid.rail.bridge mid.rail.iron mid.rail.chain mid.rail.fence', floor='floor.cobble floor.wood.pier floor.asphalt floor.tile.walk floor.cobble.warm',
  vehicle='mid.road.tram mid.road.cart mid.road.car mid.road.rickshaw', side='side.lamp side.lamp.gas side.bollard side.stonelantern side.signpost side.lamp.neon', fx='fx.mist.sea fx.gulls fx.mist.low fx.birds')

# ======================================================================= KINDS (phase 1: INITIALIZE)
# kind -> candidate recipes; the place / world words pick one by recipe style, no words -> the first.
# '*' in front = no words -> any of them by seed (wide kinds: a country, a city).
KINDS_SRC = """
tavern: tavern teahouse cyber_bar diner
hall: castle_hall sect_hall guild_hall corp_lobby mansion medicine_hall training_hall barracks
gate: castle_gate mountain_gate
street: city_street old_town east_market cyber_street
market: market east_market cyber_street
dock: docks harbor_yard
shrine: shrine_hall temple temple_steps
temple: temple shrine_hall temple_steps cliff_monastery
office: office corp_lobby police_station
lab: lab wizard_lab medicine_hall cyber_clinic
clinic: hospital medicine_hall cyber_clinic
alley: alley cyber_alley old_town
forest: forest bamboo_grove swamp
cave: cave ice_cave mine
field: road farm snowfield desert
bridge: bridge lakeside
tower: tower_base watchtower wizard_lab corp_lobby
throne: throne_room sect_hall
camp: camp war_tent
ship: ship_deck ship_cabin ship_bridge
station: train_station subway
apartment: apartment bedroom penthouse cabin
room: apartment bedroom cabin penthouse
shop: shop medicine_hall diner
workshop: garage smithy lab
arena: arena training_hall
gym: gym training_hall
library: library scripture_pavilion
prison: dungeon police_station
sewer: sewer
rooftop: rooftop cyber_rooftop
plaza: old_town city_street sect_courtyard cyber_street park
courtyard: sect_courtyard garden castle_gate
village: village east_village snow_village
town: old_town village east_market snow_village city_street
mountain: mountain_pass cliff_monastery volcano
garden: garden park bamboo_grove
school: school training_hall scripture_pavilion
corridor: corridor ship_corridor dungeon
house: apartment mansion cabin bedroom
palace: throne_room castle_hall sect_hall mansion
castle: castle_hall castle_gate throne_room
fort: castle_gate barracks watchtower
barracks: barracks bunker war_tent
warehouse: warehouse harbor_yard
factory: factory_yard warehouse smithy
hospital: hospital cyber_clinic medicine_hall
club: nightclub cyber_bar
theatre: nightclub tavern
restaurant: diner teahouse tavern
kitchen: diner tavern
bath: lakeside garden
lake: lakeside swamp beach
river: lakeside bridge docks
canal: lakeside bridge docks
coast: beach docks
island: beach volcano
desert: desert desert_ruins desert_tomb
snow: snowfield snow_village ice_cave
ruin: ruins desert_ruins wasteland crypt
tomb: crypt desert_tomb graveyard
graveyard: graveyard crypt
farm: farm east_village
road: road mountain_pass bridge
mine: mine cave
bunker: bunker server_room
monastery: cliff_monastery shrine_hall temple
bedroom: bedroom apartment penthouse
smithy: smithy garage
harbor: docks harbor_yard beach
*country: road mountain_pass beach desert snowfield lakeside forest farm volcano village
*city: old_town city_street east_market cyber_street docks factory_yard market lakeside
*wild: forest road mountain_pass lakeside ruins swamp
*default: old_town road city_street castle_hall apartment forest
"""
# word -> kind, on top of every single-word keyword of the recipes (those map to the recipe's first kind)
KIND_SYN_SRC = """
tavern: inn pub alehouse taproom saloon canteen
hall: guildhall clubhouse compound headquarters
gate: gatehouse entrance checkpoint
street: avenue boulevard lane district neighborhood neighbourhood quarter downtown
market: bazaar marketplace fair souk
dock: docks pier wharf quay jetty marina terminal port
shrine: chapel
temple: church cathedral abbey sanctum
office: bureau agency registry annex ministry council authority
lab: laboratory labs
clinic: infirmary
forest: woods grove jungle glade thicket woodland
cave: cavern grotto lair den
field: plain plains meadow fields pasture steppe grassland
tower: spire lookout
camp: campsite encampment bivouac outpost
ship: vessel galleon boat longship
station: railway metro
apartment: flat loft condo dorm residence tenement
room: chamber quarters
shop: store boutique emporium goods
workshop: yard
arena: colosseum stadium tournament
gym: gymnasium
library: archive scriptorium bookshop
prison: jail gaol
rooftop: roof
plaza: square
courtyard: court
town: hamlet settlement
mountain: peak summit cliff ridge highland highlands alpine
garden: gardens park orchard
school: academy university college institute
corridor: hallway passage
house: home estate manor villa
palace: citadel
castle: keep fortress stronghold
fort: garrison bastion
warehouse: depot storehouse
factory: foundry refinery
club: nightclub lounge
theatre: theater stage music
restaurant: cafe eatery
bath: baths bathhouse
lake: pond
river: riverside estuary ferry
coast: shore beach cove fjord seaside
island: archipelago isle
desert: dunes wasteland badlands plateau
snow: tundra glacier snowfield
ruin: ruins
tomb: crypt catacomb mausoleum
graveyard: cemetery
road: trail path highway crossroads
bunker: vault shelter hideout safehouse
harbor: harbour
country: republic federation commonwealth union kingdom empire nation realm province
city: capital metropolis megacity
"""
KIND_WEAK = 'court yard canal city town country tower station road field quarter'.split()
STYLE_EXTRA = dict(desert='plain dry sand', beach='sea island', docks='sea ship warehouses boat', lakeside='water canal boat', factory_yard='industrial steel factory',
                   snowfield='snow ice', mountain_pass='peaks', market='market stall', city_street='tram skyline', harbor_yard='containers crates', volcano='volcano',
                   farm='grass', forest='trees pines', road='plain hills', mansion='noble', throne_room='noble', castle_hall='noble castle', penthouse='noble',
                   gym='dummy tatami lockers', shop='goods shelf', hospital='medical bed', office='desk', garage='workbench toolwall', library='bookshelf',
                   apartment='home bed', tavern='kegs bar', smithy='forge anvil', lab='labbench lab', guild_hall='questboard training', tower_base='towerbase')
NOKIND = set('guild bay ring pit works mill spring span base core node net den green scar hold deck pass captain cloud entrance manual records study sector strip plant '
             'sect clan fair fallen ancient abandoned winter frozen frost luxury vip hotel suite cargo container storage herb healer physician'.split())

# ======================================================================= VOCAB (phase 3: PAINT words)
STOP = ('the and for with from that this are was not but its his her their into onto over under near beside between '
        'has have had one two three four five old new all any each also only still very much many more most some '
        'who which what when where while than then there here can may will must').split()
# name tokens that describe, not name, a part: they score inside a slot's pool but never pull a part in from outside it
ADJ = set('red blue green grey gray dark pale gold black white rose jade warm cold dim eve day night sand moss faction oak '
          'one two three open shut bare thin wide low high dry deep faded dirty violet amber pink cyan teal plum tan slate '
          'purple brown cream olive mint navy steel iron silver bone crystal marked glow heavy east neon '
          'dusk soft hot noon blood toxic ember mist autumn path meadow beach'.split())
NOTAG = set('one two three open shut bare thin wide low high deep right walk pair point pole row heavy hole glow marked air'.split())
RENAME = dict(tv='television', east='eastern', tower='watchtower', pine='pines', win='window', pic='picture', archwin='window', oval='rug', rect='rug', wall='sconce', paper='paperlantern', mark='marking')
# tag: words that mean it (single tag per word). Checked AFTER exact tags, so a word that is already a tag never gets here.
SYN_SRC = """
planks: plank wooden boards
timber: beams halftimbered
stone: stonework masonry flagstone granite flagstones
brick: brickwork redbrick
plaster: stucco whitewashed
drapes: curtain drape velvet tapestry tapestries
rock: rocky boulder boulders
metal: plating riveted
glass: glazed glassworks glasshouse
shoji: sliding
lacquer: lacquered vermilion
tent: yurt
damask: wallpaper
concrete: cement
tiles: tiled
ice: icy frozen glacial
greenhouse: conservatory botanical
servers: server mainframe datacenter
check: checkered chequered
gloss: polished
straw: thatch thatched
dirt: mud muddy earth earthen
grass: lawn turf grassy
moss: mossy
swamp: marsh bog fen mire
sand: sandy
asphalt: tarmac pavement
cobble: cobbled cobblestone cobblestones
water: flooded river lake rivers
tatami: mat mats
lava: magma molten
fireplace: fireside
flame: fire fires
stove: oven ovens furnace
kegs: keg cask casks ale beer brewery
stairs: staircase stair steps stairwell storey
bar: tap licensed
longtable: banquet feast
kitchen: kitchens kitchenette cook cooking
stage: performs performance rehearsal concert band
forge: smithing smith blacksmith
toolwall: tools tool
shelf: shelves shelving
colonnade: pillars pillar
niche: alcove alcoves
armor: armour
weaponwall: armory armoury swords spears
bookshelf: books book bookcase bookcases tomes bookshelves
alchemy: alchemist potions reagents
pews: pew
offering: offerings
medcabinet: herbs medicinal apothecary
drum: drums
dummy: dummies sparring bags
cabinets: cabinet files filing
sofa: couch
television: screenings
bed: bunk cot
cell: cells
speakers: speaker loudspeaker
ticket: tickets fare licensing
lockers: locker
blackboard: chalkboard
questboard: noticeboard bounty bounties postings
guild: guildhall
tires: tyres
console: consoles
labbench: researchers
pipes: pipe plumbing
generator: engine machine machines machinery
holo: hologram holographic holograms
lift: elevator elevators
web: cobweb cobwebs
hammocks: hammock
maptable: charts
crates: crate cargo freight
containers: container
idol: effigy
window: windows
reception: intake recruitment
optable: surgery operating
trophy: trophies
antlers: antler stag
picture: painting paintings
portrait: portraits
monitors: monitor screens displays
neonsign: billboard billboards advertisements signage
planter: flower
bones: bone skeleton skeletons skull skulls
campfire: bonfire
candelabra: candles
plant: plants potted
lamp: lamps streetlamp streetlamps lights
signpost: sign signs
stall: stalls vendor vendors seller
crystals: gem gems
fishrack: seafood fishing fishmonger
hoist: cranes
ropecoil: rope ropes
scope: telescope astronomy
trash: garbage rubbish litter
robot: drone drones android
cables: wires cable
peaks: mountain mountains alpine highland highlands
sea: ocean maritime coastal estuary harbor harbour
plain: plains plateau
skyline: cityscape highrise skyscraper skyscrapers
dunes: dune
pines: pine
hills: hill
volcano: volcanic
ruins: ruined
graves: grave
terraces: terrace terraced
factory: factories smokestack smokestacks
island: islands archipelago
cliffs: cliff
ship: ships shipping shipbuilding longship longships
citywall: seawall rampart ramparts
train: trains railway rail trams
warehouses: warehouse
boat: boats ferry ferries
trees: tree
awnings: awning
lantern: lanterns
panels: fluorescent
spots: spotlights
torch: torches torchlit
motes: dust dusty
haze: smoke smoky
petals: blossoms
mist: misty foggy
gulls: seagulls gull
snowwind: blizzard
snowfall: snowing
steam: steaming
drip: dripping damp
rain: rainy storm stormy downpour drizzle
eve: evening sunset
dusk: twilight
day: daylight morning
grey: overcast gray
night: midnight
fantasy: medieval kingdom knight knights sword magic dragon feudal runestone runestones rune
noble: royal king queen lord opulent grand prestige clan
rustic: humble rural peasant working
sacred: holy priest priestly faith fellowship rites prayer
wuxia: cultivation cultivator xianxia murim dynasty immortal sects
modern: electric phone phones apartments corporate university pop
cyber: megacity chrome cybernetic synth augmented megacorp arcology
horror: haunted cursed eldritch undead
nautical: naval sailor sailors fjord fjords
desert: arid
snow: frost winter northern arctic snowy
under: underground
medical: clinic hospital healing triage treatment wards
military: guard guards soldiers garrison mercenary security
magic: arcane runes mana wizard
garage: repair repairs
school: students institute academy scholarships
training: gym
diner: breakfast food canteen
industrial: foundries industry
corp: corporation company
tech: proprietary tooling
transit: terminal
street: neighborhood neighbourhood
home: residence rents
study: universities scholar scholars
tea: teahouse
club: nightlife
"""
BROAD = {'fog': ['mist'], 'neon': ['cyber'], 'jade': ['wuxia'], 'pagoda': ['wuxia'], 'bamboo': ['wuxia'], 'holo': ['cyber'], 'castle': ['fantasy'],
         'ice': ['snow'], 'sea': ['nautical'], 'ship': ['nautical'], 'robot': ['cyber'], 'torch': ['fantasy'], 'flame': ['fireplace', 'campfire', 'brazier', 'torch', 'forge'],
         'timber': ['rustic'], 'lantern': ['paperlantern', 'stonelantern'], 'factory': ['industrial'], 'train': ['transit'], 'servers': ['tech'],
         'shoji': ['wuxia'], 'lacquer': ['wuxia'], 'damask': ['mansion'], 'throne': ['noble'], 'altar': ['sacred'], 'bookshelf': ['study'],
         'rain': ['puddle', 'grey'], 'snowfall': ['snow'], 'peaks': ['snow'], 'mist': ['fog'], 'cobble': ['fantasy'], 'asphalt': ['modern'],
         'modern': ['street'], 'sect': ['wuxia'], 'steel': ['industrial'], 'pines': ['snowpine'], 'barrel': ['barrels', 'kegs'],
         'coffin': ['coffins'], 'tree': ['trees'], 'tanks': ['tank'], 'candle': ['candelabra'], 'crystal': ['crystals'], 'watchtower': ['parapet'],
         'log': ['logs'], 'bone': ['bones'], 'server': ['servers'], 'city': ['skyline'], 'tile': ['tiles'], 'wood': ['planks']}
PULL = 'sky far seadeco wall floor rug big tall high low side hang wlight fx mid frame vehicle boat'.split()
# establishing view: a country or a city is one calm landscape / skyline, from its dominant `max` words. Only these
# slots are drawn (no street fronts, vehicles, frames, side props) and only sky / far parts are pulled in by name.
VIEW = {'kinds': ['country', 'city'], 'max': 3, 'pull': ['sky', 'far'],
        'slots': 'sky clouds far seadeco mid mid2 boat floor flag fx grade vig'.split()}
# ambiences that sit together: a part at home only in ambiences that are neither named nor near a named one is left out
AMB_NEAR = {'modern': ['cyber'], 'cyber': ['modern'], 'fantasy': ['horror', 'wuxia'], 'horror': ['fantasy', 'modern'], 'wuxia': ['fantasy']}
# emblems a faction gets when its words name none (claw, eye, sword, flame, lotus, moon are asked for by name)
EMBLEM_PLAIN = ['emblem.' + k for k in 'bar cross sun diamond chevron tower wave tree ring bolt'.split()]


def _table(src):
    out = {}
    for line in src.strip().splitlines():
        k, v = line.split(':')
        out[k.strip()] = v.split()
    return out


FIRST = {RENAME.get(t, t) for n in KIT for t in n.split('.')[1:2]}      # object names; as a later token they are a material / setting


def part_tags(name, p):
    """-> (all tags, object tags). Name tokens become tags: 'big.bookshelf.ladder' -> bookshelf (object), ladder."""
    toks = [RENAME.get(t, t) for t in (t.rstrip('0123456789') for t in name.split('.')[1:]) if len(RENAME.get(t, t)) >= 3 and t not in NOTAG and not (t == 'road' and p['kind'] == 'vehicle')]
    obj = [t for i, t in enumerate(toks) if i == 0 or (t not in ADJ and t not in FIRST)]
    if p['kind'] in ('vig', 'grade', 'banner', 'emblem', 'flag', 'beam') or p['kind'].startswith('bay'):
        obj = []
    return sorted(set(toks) | {RENAME.get(t, t) for t in p['tags']}), sorted(set(obj))


def vocab_doc():
    import livery
    syn = {w: t for t, ws in _table(SYN_SRC).items() for w in ws}
    tags = {t for n, p in KIT.items() for t in part_tags(n, p)[0]} | {s for r in RECIPES.values() for s in r['style']}
    for ty in TYPES:                                       # recipe style = its families + what its keywords / id mean
        ws = [w for w in ty['kw'].replace(' ', '|').split('|') + ty['id'].split('_') + STYLE_EXTRA.get(ty['id'], '').split()]
        RECIPES[ty['id']]['special'] = RECIPES[ty['id']]['style'] in (['wuxia'], ['cyber'])
        st = RECIPES[ty['id']]['about'] = []
        for w in ws:
            t = w if w in tags else syn.get(w) or (w[:-1] if w.endswith('s') and w[:-1] in tags else None)
            if t and t not in st and t not in RECIPES[ty['id']]['style']:
                st.append(t)
    tags = sorted(tags)
    bad = sorted(t for t in set(syn.values()) | set(BROAD) | {b for v in BROAD.values() for b in v} if t not in tags)
    assert not bad, ('syn / broad targets that are not tags', bad)
    kinds, spread = {}, []
    for k, v in _table(KINDS_SRC).items():
        if k[0] == '*':
            k = k[1:]
            spread.append(k)
        assert all(r in RECIPES for r in v), (k, v)
        kinds[k] = v
    first = {}                                             # recipe -> the generic kind that lists it first
    for k, v in kinds.items():
        first.setdefault(v[0], k)
    for rid in RECIPES:
        kinds.setdefault(rid, [rid])
    ksyn = {}
    for ty in TYPES:                                       # recipe keywords (single words) -> that recipe's kind
        for w in ty['kw'].split('|'):
            if ' ' not in w and w not in kinds and w not in NOKIND:
                ksyn.setdefault(w, first.get(ty['id'], ty['id']))
    for a, r in ALIASES.items():
        if a not in kinds:
            ksyn.setdefault(a, first.get(r, r))
    for k, ws in _table(KIND_SYN_SRC).items():
        assert k in kinds, k
        for w in ws:
            if w not in kinds:
                ksyn[w] = k
    import wordread
    dead = sorted(w for w in set(syn) | set(ksyn) | set(kinds) if w in wordread.STOP)   # the shared base tokenizer drops these first
    assert not dead, dead
    assert all(e in KIT for e in EMBLEM_PLAIN) and all(k in kinds for k in VIEW['kinds'])
    return {'format': 'pixel-rooms-vocab/2', 'stop': sorted(STOP), 'tags': tags, 'syn': dict(sorted(syn.items())), 'broad': BROAD,
            'ambience': sorted({s for r in RECIPES.values() for s in r['style']}), 'amb_near': AMB_NEAR, 'view': VIEW, 'emblem_plain': EMBLEM_PLAIN,
            'pull': PULL, 'weights': {'place': 4, 'place_broad': 2, 'world': 2, 'world_broad': 1, 'faction_part': 3},
            'kinds': kinds, 'kind_spread': spread, 'kind_syn': dict(sorted(ksyn.items())), 'kind_weak': KIND_WEAK, 'kind_default': 'default',
            'livery': livery.LIVERY, 'livery_accent': livery.ACCENT, 'colour_words': livery.COLOUR_WORDS, 'accent_words': livery.ACCENT_WORDS,
            'recipes': RECIPES}
