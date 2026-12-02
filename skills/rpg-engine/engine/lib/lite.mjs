// lite.mjs — BookRPG Lite helpers: the apps' economy/loot/travel math, ported exactly so a skill-only
// campaign gets the same numbers the Python/Rust apps would. Pure functions, no file IO.
// Sources (numbers copied from python/rpgtui/data/*.json — change them THERE first, then here):
//   quests.py band/clamp_reward/day_keep, trade.py rep_price/_base/stock floor/haggle cut,
//   loot.py clamp_stats (+ practice.normalize_skill), explore.py travel (leg minutes, road roll targets).
// CODE-01: outputs are GM-internal numbers; narrate them, never dump the JSON to the player.

// eras.json: coin, cheapest meal tier, cheapest lodging tier, settlement size %.
export const ERAS = {
  tribal: { coin: 'shells', meal: 1, lodging: 1, sizes: { camp: 80, village: 100 } },
  ancient: { coin: 'obols', meal: 1, lodging: 2, sizes: { village: 80, town: 100, city: 130 } },
  medieval: { coin: 'pennies', meal: 1, lodging: 2, sizes: { village: 80, town: 100, city: 130 } },
  wuxia: { coin: 'taels', meal: 1, lodging: 1, sizes: { village: 80, town: 100, city: 130 } },
  renaissance: { coin: 'ducats', meal: 1, lodging: 1, sizes: { village: 80, town: 100, city: 130 } },
  industrial: { coin: 'shillings', meal: 1, lodging: 2, sizes: { village: 80, town: 100, city: 130 } },
  modern: { coin: 'dollars', meal: 10, lodging: 60, sizes: { town: 90, city: 110, metropolis: 140 } },
  scifi: { coin: 'credits', meal: 5, lodging: 20, sizes: { outpost: 90, colony: 100, station: 120, 'hive city': 140 } },
};
const DEFAULT_ERA = 'medieval';

// difficulty.json (consequence dial) + quests.json + trade.json + loot.json + explore.json
const DIAL_TARGET = { gentle: -1, fair: 0, brutal: 1 };
const QUEST = {
  band: [[2, 5], [5, 12], [12, 30], [30, 75], [75, 200]], dial_pct: { gentle: 100, fair: 100, brutal: 125 },
  size_cap: { camp: 1, village: 2, outpost: 2, town: 3, colony: 3, station: 4, city: 5, metropolis: 5, 'hive city': 5 },
  size_cap_default: 3,
};
const TRADE = {
  min: -100, max: 100,
  tiers: [[-100, 'hated'], [-59, 'hostile'], [-29, 'unfriendly'], [-9, 'neutral'], [10, 'friendly'], [30, 'honored'], [60, 'revered']],
  classes: { food: 1, drink: 1, supplies: 3, clothing: 6, tool: 8, medicine: 10, curio: 20, weapon: 25, armor: 40, luxury: 60, mount: 150, rare: 300 },
  grades: { common: 1, fine: 3, masterwork: 10 }, floor_base: 60, floor_per_rank: 5, default_rank: 2,
  cut_pct: { 'exceptional success': 15, 'full success': 10, 'partial success': 5, complication: 0, failure: 0 },
};
const LOOT = {
  tiers: {
    common: { stat_max: 0, stat_total: 0, durability: 20, upgrade_max: 1 },
    uncommon: { stat_max: 1, stat_total: 1, durability: 30, upgrade_max: 2 },
    rare: { stat_max: 1, stat_total: 2, durability: 40, upgrade_max: 3 },
    epic: { stat_max: 2, stat_total: 3, durability: 60, upgrade_max: 4 },
    legendary: { stat_max: 2, stat_total: 4, durability: 80, upgrade_max: 5 },
  },
  max_stats: 3, durable_kinds: ['weapon', 'armor', 'shield', 'tool', 'outfit'],
};
const EXPLORE = { danger_target: [0, 5, 7, 9], speed_min: 25, speed_max: 400, ration_every: 480 };
// practice.json aliases (skill name -> canonical id), used by the loot stat clamp.
const ALIASES = {
  cooking: ['cook', 'cookery', 'culinary', 'culinary arts', 'chef', 'kitchen work'],
  swordsmanship: ['sword', 'swords', 'swordplay', 'fencing', 'blade work', 'bladework'],
  archery: ['bow', 'bows', 'bowmanship', 'shooting a bow'], stealth: ['sneak', 'sneaking', 'hiding', 'hide'],
  medicine: ['healing', 'first aid', 'physician', 'surgery'], herbalism: ['herbs', 'herb lore', 'herbology'],
  smithing: ['smith', 'blacksmithing', 'forging', 'metalwork'], riding: ['horse riding', 'horsemanship', 'ride'],
  swimming: ['swim'], persuasion: ['persuade', 'diplomacy', 'negotiation'],
  athletics: ['climbing', 'climb', 'running', 'jumping'], lockpicking: ['lock picking', 'picking locks'],
  'unarmed combat': ['brawling', 'fist fighting', 'hand to hand', 'hand-to-hand'],
};

const slug = (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
const ALIAS = {};
for (const [c, alts] of Object.entries(ALIASES)) for (const a of [c, ...alts]) ALIAS[slug(a)] = c;
const fdiv = (a, b) => Math.floor(a / b);
const int = (v) => { const m = String(v ?? '').match(/-?\d+/); return m ? Number(m[0]) : null; };

export function skillId(name) {   // practice.normalize_skill(name)[0], no sheet matching
  let s = String(name ?? '').toLowerCase().replace(/\([^)]*\)/g, ' ').replace(/[-+]?\d+(?:\/\d+)?/g, ' ');
  s = s.replace(/_/g, ' ').split(/\s+/).filter(Boolean).join(' ');
  return slug(ALIAS[slug(s)] ?? s);
}

export function levelOf(v) {      // difficulty.level_of: first word, unknown = fair
  const w = (String(v ?? '').trim().split(/\s+/)[0] || '').replace(/^[*_`.,;:()]+|[*_`.,;:()]+$/g, '').toLowerCase();
  return w in DIAL_TARGET ? w : 'fair';
}

export function era(name) {
  const k = String(name ?? '').split('+')[0].trim().toLowerCase();
  return { key: ERAS[k] ? k : DEFAULT_ERA, ...ERAS[ERAS[k] ? k : DEFAULT_ERA] };
}
export const sizePct = (e, size) => e.sizes[String(size ?? '').toLowerCase()] ?? 100;
export const dayKeep = (e) => Math.max(1, e.lodging + e.meal);

// ---- quests: reward band = day_keep x band[rank-1] x size % x dial % / 10000; dial never cuts
export function band(keep, rank, size = 100, level = 'fair') {
  const [lo, hi] = QUEST.band[rank - 1];
  const k = keep * size * QUEST.dial_pct[levelOf(level)];
  return [Math.max(1, fdiv(lo * k, 10000)), Math.max(1, fdiv(hi * k, 10000))];
}
export const clampReward = (p, lo, hi) => (p == null ? fdiv(lo + hi, 2) : Math.max(lo, Math.min(hi, p)));

export function reward({ era: en, size, rank = 1, level, proposed } = {}) {
  const e = era(en);
  const r = Math.max(1, Math.min(5, int(rank) ?? 1));
  const cap = QUEST.size_cap[String(size ?? '').toLowerCase()] ?? QUEST.size_cap_default;
  const [lo, hi] = band(dayKeep(e), r, sizePct(e, size), level);
  return { coin: e.coin, keep: dayKeep(e), rank: r, max_rank_here: cap, band: [lo, hi],
    reward: clampReward(proposed == null ? null : int(proposed), lo, hi) };
}

// ---- trade: tier, base x standing, merchant floor, haggle cut
export const tier = (v) => TRADE.tiers.filter(([lo]) => Math.max(v, TRADE.min) >= lo).at(-1)[1];
export function repPrice(base, value) {
  const v = Math.max(TRADE.min, Math.min(TRADE.max, value));
  return Math.max(1, fdiv(base * (10000 - 25 * v) + 5000, 10000));
}
export function wareBase(e, size, cls, grade) {
  const c = TRADE.classes[cls] ?? TRADE.classes.supplies;
  const g = TRADE.grades[grade] ?? 1;
  return Math.max(1, fdiv(e.meal * c * g * sizePct(e, size) + 50, 100));
}
export const floorOf = (base, rank) => Math.max(1, fdiv(base * (TRADE.floor_base + TRADE.floor_per_rank * rank), 100));

export function price({ era: en, size, class: cls = 'supplies', grade = 'common', base, standing = 0, rank } = {}) {
  const e = era(en);
  const b = base != null ? Math.max(1, int(base)) : wareBase(e, size, cls, grade);
  const r = Math.max(0, Math.min(5, int(rank) ?? TRADE.default_rank));
  const v = Math.max(TRADE.min, Math.min(TRADE.max, int(standing) ?? 0));
  const fl = floorOf(b, r);
  return { coin: e.coin, base: b, floor: fl, standing: v, tier: tier(v), price: Math.max(fl, repPrice(b, v)) };
}

const degree = (m) => (m >= 5 ? 'exceptional success' : m >= 0 ? 'full success' : m >= -3 ? 'partial success' : 'failure');

// haggle round: opposed 2d6 (hero rank + mods vs merchant rank); a tie = complication; cut comes off the CURRENT price
export function haggle({ price: old, floor = 1, total, opp, degree: dg } = {}) {
  const d = dg ?? (int(total) - int(opp) === 0 ? 'complication' : degree(int(total) - int(opp)));
  const cut = TRADE.cut_pct[d] ?? 0;
  const p = int(old), fl = int(floor) ?? 1;
  const next = cut ? Math.max(fl, p - Math.max(1, fdiv(p * cut, 100))) : p;
  return { degree: d, cut_pct: cut, old: p, price: next, at_floor: next <= fl, soured: d === 'failure' };
}

// ---- loot: AI-proposed {stat: n} -> [[stat, n]] clamped to the rarity tier (max 3 stats)
export function clampStats(stats, rarity) {
  const t = LOOT.tiers[rarity] ?? LOOT.tiers.common;
  const got = {};
  if (stats && typeof stats === 'object' && !Array.isArray(stats)) {
    for (const [k, v] of Object.entries(stats)) {
      const sid = skillId(k), n = int(v);
      if (sid && n) got[sid] = Math.max(got[sid] ?? n, n);
    }
  }
  const order = Object.entries(got).sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
  const out = []; let total = 0;
  for (const [sid, n0] of order.slice(0, LOOT.max_stats)) {
    const n = Math.min(n0, t.stat_max, t.stat_total - total);
    if (n > 0) { out.push([sid, n]); total += n; }
  }
  return [out, JSON.stringify(order) !== JSON.stringify(out)];
}

export function loot({ stats, rarity, kind } = {}) {
  const r = LOOT.tiers[String(rarity ?? '').toLowerCase()] ? String(rarity).toLowerCase() : 'common';
  const [s, changed] = clampStats(stats, r);
  const t = LOOT.tiers[r];
  const dur = LOOT.durable_kinds.includes(String(kind ?? '').toLowerCase()) ? t.durability : 0;
  return { rarity: r, stats: s.map(([k, n]) => `${k}+${n}`).join(', '), clamped: changed || r !== String(rarity ?? '').toLowerCase(),
    durability: dur ? `${dur}/${dur}` : '-', upgrade_max: t.upgrade_max };
}

// ---- travel: leg minutes at a speed %, road roll target per dangerous leg, encounter odds, rations
const P2D6 = (() => { const p = {}; for (let a = 1; a <= 6; a++) for (let b = 1; b <= 6; b++) p[a + b] = (p[a + b] || 0) + 1 / 36; return p; })();
export function legOdds(target, cap = 0) {   // degree on 2d6 + cap vs target: failure = ambush, partial = encounter
  let amb = 0, enc = 0;
  for (const [s, p] of Object.entries(P2D6)) {
    const m = Number(s) + cap - target;
    if (m < -3) amb += p; else if (m < 0) enc += p;
  }
  const pct = (x) => Math.round(x * 100);
  return { ambush: pct(amb), encounter: pct(enc), quiet: 100 - pct(amb) - pct(enc) };
}

export function travel({ legs = [], speed = 100, level, capability = 0, rolls = [] } = {}) {
  const sp = Math.max(EXPLORE.speed_min, Math.min(EXPLORE.speed_max, int(speed) ?? 100));
  const out = []; let cum = 0, stop = null, k = 0;
  for (const l of legs) {
    const m = Math.max(1, fdiv((int(l.minutes) ?? 0) * 100 + sp - 1, sp));
    const d = Math.max(0, Math.min(3, int(l.danger) ?? 1));
    const leg = { to: l.to ?? '', minutes: m, danger: d };
    if (d > 0) {
      leg.target = Math.max(2, EXPLORE.danger_target[d] + DIAL_TARGET[levelOf(level)]);
      Object.assign(leg, legOdds(leg.target, capability));
      const roll = rolls[k++];
      if (roll != null) {   // the 2d6 sum already rolled for this leg (DICE.md)
        const dg = degree(int(roll) + capability - leg.target);
        leg.result = dg === 'failure' ? 'ambush' : dg === 'partial success' ? 'encounter' : 'quiet';
      }
    }
    out.push(leg);
    if (leg.result === 'ambush' || leg.result === 'encounter') { stop = cum + fdiv(m, 2); break; }
    cum += m;
  }
  const minutes = stop ?? cum;
  return { speed: sp, legs: out, minutes, stopped_on_road: stop != null, rations: fdiv(minutes, EXPLORE.ration_every) };
}

// ---- power (docs/features/power-system.md; hand kit POWER-01..07 in references/power.md)
// skillatoms.json `scale` (tier factor x ladder_mult^realm, max_step) + rewards.json (deed tiers, floors, dp_pct).
const SCALE = { tiers: { mundane: [1, 'one person / one room'], heightened: [2, 'a crowd / a building'],
  supernatural: [4, 'a district / a battlefield'], mythic: [10, 'a city / a mountain'] }, ladder_mult: 2, max_step: 12 };
const REWARD = { tiers: ['minor', 'major', 'epic', 'legendary'], quest_rank: [0, 0, 1, 2, 2], boss: 1, climax: 2,
  depth: [[2, 1], [10, 2], [50, 3]], days: [[7, 1], [30, 2], [180, 3]], test: { outer: 0, inner: 1, core: 2 },
  floors: { minor: [0, '', 1, false], major: [4, 'uncommon', 2, false], epic: [10, 'epic', 3, true], legendary: [25, 'legendary', 5, true] } };
const RARITY = ['common', 'uncommon', 'rare', 'epic', 'legendary'];
const DANGER = { safe: 0, wild: 1, dungeon: 2, deep: 3, boss: 3 };
const nat = (v) => { const m = String(v ?? '').match(/^\s*(\d+)\s*$/); return m ? Number(m[1]) : 0; };   // rewards._int
const step = (n, table) => Math.max(0, ...table.filter(([at]) => n >= at).map(([, s]) => s));
const atLeast = (t, cap) => Object.entries(P2D6).reduce((a, [s, p]) => a + (Number(s) + cap >= t ? p : 0), 0);

// how far a skill reaches (who / how far / how much), never harm, heal or roll; unknown tier = x1 (old saves)
export function scale(tierName, realm = 0) {
  const t = SCALE.tiers[tierName] ? tierName : 'mundane';
  const r = Math.min(SCALE.max_step, nat(realm));
  return { tier: t, realm: r, factor: SCALE.tiers[t][0] * SCALE.ladder_mult ** r, unit: SCALE.tiers[t][1] };
}
// rewards.deed_tier + a breakthrough (realm entered: 1 = first past Master = legendary, else epic) + a test placement
export function deedTier(f = {}) {
  const qr = nat(f.quest_rank), rl = nat(f.realm);
  const s = Math.max(qr ? REWARD.quest_rank[Math.min(qr, 5) - 1] : 0, f.boss === true ? REWARD.boss : 0,
    f.climax === true ? REWARD.climax : 0, step(nat(f.depth), REWARD.depth), step(nat(f.days), REWARD.days),
    rl ? (rl === 1 ? 3 : 2) : 0, REWARD.test[String(f.test ?? '').toLowerCase()] ?? 0);
  return REWARD.tiers[Math.min(s, 3)];
}
// rewards.floors: dp x the dial's dp_pct (the dial never cuts); consumables count at half, never an epic+ headline alone
export function rewardFloor(tierName, level = 'fair') {
  const t = REWARD.floors[tierName] ? tierName : 'minor';
  const [dp, rarity, skill, title] = REWARD.floors[t];
  return { tier: t, dp: fdiv(dp * QUEST.dial_pct[levelOf(level)], 100), rarity, skill, title };
}
// POWER-04: entering realm r = 7r days of seclusion, 2r DP (or one rare+ consumable/manual), insight 2d6 + mind/spirit
// vs T 10 + r, each mission / insight / treasure -1 (max -3); failure = a priced setback, retry after 7 days
export function breakthrough(realm = 1, help = 0, capability = null) {
  const r = Math.max(1, Math.min(SCALE.max_step, nat(realm) || 1));
  const target = 10 + r - Math.min(3, nat(help));
  const out = { realm: r, days: 7 * r, dp_cost: 2 * r, target, retry_days: 7, deed: r === 1 ? 'legendary' : 'epic' };
  if (capability != null) out.success_pct = Math.round(atLeast(target, int(capability) ?? 0) * 100);
  return out;
}
// POWER-07: a find's rarity from the place's danger and the roll's degree (null = nothing; partial = a lesser find + a cost)
export function find(place = 'wild', margin = 0) {
  const d = DANGER[String(place).toLowerCase()] ?? 1, dg = degree(int(margin) ?? 0);
  const i = dg === 'exceptional success' ? d + 1 : dg === 'full success' ? d : dg === 'partial success' ? d - 1 : null;
  return { place: Object.keys(DANGER).find((k) => DANGER[k] === d), degree: dg, rarity: i == null ? null : RARITY[Math.max(0, i)] };
}
// K5: a wildcard event's SIZE from a 2d6 roll (2-7 minor, 8-10 major, 11 epic, 12 legendary); the AI invents the event
export const eventSize = (roll) => { const n = nat(roll); return n >= 12 ? 'legendary' : n === 11 ? 'epic' : n >= 8 ? 'major' : 'minor'; };

// ---- kind line flavour (combinatorial-skills.md; skillatoms.validate + kind_line, ported; GENERATED from
// skillatoms.json by the lead's gen script: change the JSON first). The skill keeps no atoms (TAG-04): this is a
// one-look flavour line for a skill the GM just invented, e.g. 'harm · frost · lance · foe · ranged [heightened]'.
const KIND = {
  axes: ["verb", "element", "form", "target", "delivery", "mod", "body"],
  limits: {"verb": 1, "element": 2, "form": 1, "target": 1, "delivery": 1, "mod": 2, "body": 1, "wild": 2}, stems: [["ies", "y"], ["ing", ""], ["ed", ""], ["es", ""], ["s", ""]], min_stem: 3, wild_len: 24,
  max_input: 12, powers: ["mundane", "heightened", "supernatural", "mythic"],
  atoms: {
    verb: "harm:m:damage,hurt,attack,strike,wound,kill,slay,hit,smite,destroy|heal:m:restore,cure,regenerate,regen,recover,soothe,medicine,bandage,treat,first-aid,surgery,nurse|bind:m:hold,grapple,entangle,restrain,paralyze,stun,pin,freeze-in-place|reveal:m:expose,scan,uncover,find,detect,identify,analyze,read|hide:m:conceal,stealth,vanish,camouflage,disguise,sneak,blend|ward:m:shield,protect,block,guard,deflect,parry,defend,resist|drain:s:leech,siphon,absorb,steal,devour,feed|empower:h:buff,boost,strengthen,enhance,bless,aid|weaken:m:debuff,curse,hex,sap,cripple,blind,sicken|move:m:push,pull,teleport,dash,blink,leap,fly,jump,climb,run,swim,throw|create:m:conjure,forge,make,craft,build,shape,brew,weave,cook|transform:s:change,morph,shift,polymorph,transmute,alter,shapeshift|summon:s:call,companion,familiar,minion,servant,beckon|charm:m:persuade,seduce,beguile,enthrall,befriend,convince,flatter,woo|fear:m:terrify,frighten,dread,intimidate,scare,cow,menace|silence:m:mute,quiet,suppress,nullify,jam,gag|cleanse:m:purify,dispel,exorcise,wash,detox,banish|mark:m:tag,brand,track,label,pinpoint,hunt|mend:m:repair,fix,patch,rebuild,sew,tune|sense:m:perceive,feel,see,hear,smell,notice,listen,foresee|deceive:m:bluff,lie,feint,con,trick,cheat,forge-papers,pretend|perform:m:entertain,act,play,acting,busk,showmanship,recite|negotiate:m:bargain,haggle,deal,trade,barter,broker,mediate|command:m:order,lead,rally,inspire,direct,commandeer,drill|insight:m:read-a-person,cold-read,empathy,judge-character,intuit,profile,tell|open:m:pick-lock,lockpick,unlock,pick,pry,breach,crack,bypass|steer:m:drive,pilot,ride,sail,navigate,helm|endure:m:withstand,steady,balance,toughen,survive,brace,sure-footed,footing,grip,keep",
    element: "fire:m:flame,heat,burn,ember,plasma,inferno,blaze,fiery,scorch|frost:m:ice,cold,snow,freeze,chill,glacier|storm:h:lightning,thunder,shock,electric,electricity,volt,spark,static|earth:m:stone,rock,sand,quake,mud,crystal,soil,dust|water:m:tide,rain,flood,sea,river,wet,liquid,ocean|wind:m:air,gale,gust,breeze,tornado,whirlwind|light:h:radiance,holy,sun,glow,photon,dawn,divine,laser|shadow:h:dark,darkness,shade,night,gloom,umbra|blood:m:gore,bleed,hemo,crimson,vein|bone:m:skeleton,marrow,skull,ivory|poison:m:venom,toxin,toxic,sting,drug,sedative|decay:h:rot,acid,corrosion,rust,radiation,entropy,wither,blight,plague|plant:m:wood,vine,thorn,leaf,flower,herb,tree,fungus,moss,reed|metal:m:iron,steel,chrome,alloy,bronze,silver,gold|sound:m:sonic,noise,song,music,roar,scream,resonance|time:m:clock,haste,slow,rewind,temporal,moment|space:m:gravity,warp,portal,distance,dimension,void-gate|mind:s:psychic,psionic,thought,memory,will,telepathy,emotion|dream:s:sleep,illusion,nightmare,vision,phantasm,mirage|void:m:null,nothing,abyss,antimatter,oblivion,emptiness|spirit:s:soul,ghost,qi,chi,mana,ki,aether,ether,essence,spectral|force:m:kinetic,impact,momentum,telekinetic,telekinesis,pressure,blunt|signal:m:data,code,digital,network,radio,hack,cyber,program,machine|life:h:vital,vitality,growth,flesh,pulse,breath|chance:m:luck,cards,dice,gamble,fortune,odds,gambling|coin:m:money,wealth,gold-coin,price,market,goods,credit|lore:m:knowledge,books,history,science,study,law,legal,evidence,records",
    form: "bolt:m:missile,dart,shot,projectile,bullet,arrow,needle|lance:m:spear,spike,javelin,pike,lancet|wave:h:pulse-wave,surge,ripple,shockwave,cone|burst:m:explosion,blast,nova,bomb,explode,eruption|aura:s:field,presence,emanation,halo|wall:m:barrier,fence,rampart,dome,bulwark|blade:m:sword,edge,cut,slash,knife,claw,saber,dagger|mist:m:fog,cloud,smoke,gas,haze,vapor,steam|chain:m:link,tether,whip,lash,rope,net|rune:h:sigil,glyph,seal,circle,symbol,talisman-mark,formation|beam:h:ray,stream,jet|swarm:h:horde,flock,insects,motes,drones,pack,bees|seed:m:spore,egg,germ,bud|cloak:m:veil,mantle,shroud,coat,armor,skin-layer|step:m:stride,stance,dance,footwork,gait,pose|orb:h:sphere,ball,globe,bubble",
    target: "self:m:me,myself,user,caster,own,personal,hero|foe:m:enemy,target,opponent,monster,single,rival,prey|ally:m:friend,party,comrade,partner,team|object:m:thing,door,lock,tool,device,material,container|place:m:ground,terrain,land,location,floor,surface,room,road|area:m:zone,all,everyone,group,crowd,radius,around",
    delivery: "touch:m:hand,contact,grasp,palm,kiss|weapon:m:armed,melee,blow,swing,gun,bow|passive:m:always,innate,constant,reflex,instinct,permanent,trait,habit|ranged:m:thrown,shoot,far,afar,long-range,projected,fire-at|sight:m:gaze,glance,look,stare,line-of-sight,eye-contact|voice:m:word,shout,chant,command,speech,whisper,sing,spoken|ritual:m:rite,ceremony,prayer,incantation,meditation,offering|trap:m:snare,mine,tripwire,ambush,lure,bait|item:m:talisman,amulet,charm-item,relic,gadget,potion,scroll,consumable,card",
    mod: "lingering:m:lasting,persistent,over-time,linger,ongoing,slow-burn|chained:h:chaining,arcing,jumping,bouncing,ricochet|delayed:m:timed,delay,later,fuse|silent:m:soundless,noiseless,muffled|wide:m:large,broad,big,huge,sweeping,giant|piercing:m:pierce,penetrating,armor-piercing,puncture|homing:h:seeking,guided,unerring,never-miss|echo:h:repeat,echoing,recurring,again|twin:m:double,pair,dual,split,two|reversed:h:inverse,reverse,mirror,reflect,backfire|hidden:m:unseen,covert,secret,subtle,invisible|rooted:m:anchored,stationary,planted,immovable,slip-proof,nonslip|swift:m:fast,quick,instant,rapid,speed,flash|heavy:m:crushing,massive,weighty,brutal|precise:m:accurate,exact,critical,careful-aim,pinpoint-aim|sustained:m:channel,channeled,focus,held,concentration|triggered:m:reactive,counter,retaliate,conditional,when-hit|spreading:h:contagious,infectious,spread,viral,catching|shaped:m:sculpted,controlled,selective,careful|volatile:m:unstable,chaotic,random,wild-surge,risky|sure:m:reliable,stable,unfailing,dependable,surefooted,never-slip|ethereal:s:phasing,intangible,ghostly,incorporeal|bound:m:oath,sworn,contract,pact,vow|resonant:h:harmonic,attuned,sympathetic,linked",
    body: "eyes:m:eye,pupil,pupils,eyesight|hands:m:fingers,fist,knuckles,wrist|veins:m:bloodstream,arteries,circulation|skin:m:hide,scales,pores,hide-skin|lungs:m:breathing,lung,chest-air|frame:m:spine,posture,back,joints|throat:m:vocal,tongue,mouth,jaw|heart:m:core,chest,heartbeat|legs:m:feet,foot,knees,leg,soles|nerves:m:brain,reflexes,senses,nervous|hair:m:mane,fur,braid|gut:m:stomach,belly,digestion|wings:s:wing,feathers,flight|horns:s:horn,antlers,tusks",
  },
};
// BEGIN-KIND-CODE
const kkey = (s) => String(s ?? '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim().split(/\s+/).filter(Boolean).join('-');
let KIDX = null;   // term -> 'axis:id' (ids first, then listed words; first wins) + 'axis:id' -> power
function kindIndex() {
  if (KIDX) return KIDX;
  const idx = new Map(), pw = new Map(), rows = [];
  for (const ax of KIND.axes) for (const r of KIND.atoms[ax].split('|')) {
    const [id, p, w] = r.split(':');
    rows.push([ax, id, w ? w.split(',') : []]);
    pw.set(`${ax}:${id}`, KIND.powers.find((x) => x[0] === p));
  }
  for (const [ax, id] of rows) if (!idx.has(id)) idx.set(id, `${ax}:${id}`);
  for (const [ax, id, ws] of rows) for (const w of ws) { const k = kkey(w); if (!idx.has(k)) idx.set(k, `${ax}:${id}`); }
  KIDX = { idx, pw };
  return KIDX;
}
function klook(k) {
  const { idx } = kindIndex();
  const vs = [k, ...KIND.stems.filter(([s]) => k.endsWith(s) && k.length - s.length >= KIND.min_stem).map(([s, r]) => k.slice(0, -s.length) + r)];
  for (const v of vs) if (idx.has(v)) return idx.get(v);
  return null;
}
function kmap(word) {
  let raw = String(word).trim().toLowerCase();
  const i = raw.indexOf(':');
  if (i >= 0 && raw.slice(0, i) === 'wild') { const k = kkey(raw.slice(i + 1)).slice(0, KIND.wild_len); return k ? [`wild:${k}`] : []; }
  if (i >= 0 && KIND.axes.includes(raw.slice(0, i))) {
    const k = kkey(raw.slice(i + 1));
    if (kindIndex().pw.has(`${raw.slice(0, i)}:${k}`)) return [`${raw.slice(0, i)}:${k}`];
    raw = raw.slice(i + 1);
  }
  const k = kkey(raw);
  if (!k) return [];
  const hit = klook(k);
  if (hit) return [hit];
  const hits = k.split('-').map(klook).filter(Boolean);
  return hits.length ? hits : [`wild:${k.slice(0, KIND.wild_len)}`];
}
// skillatoms.validate (atoms only) + kind_line: free tag words (a list or one comma string) -> {atoms, line, power}
export function kind(tags) {
  const list = (typeof tags === 'string' ? tags.split(',') : Array.isArray(tags) ? tags : []).slice(0, KIND.max_input);
  const out = [], n = {};
  for (const w of list) {
    if (typeof w !== 'string') continue;
    for (const a of kmap(w)) {
      const ax = a.split(':')[0];
      if (out.includes(a) || (n[ax] ?? 0) >= KIND.limits[ax]) continue;
      n[ax] = (n[ax] ?? 0) + 1;
      out.push(a);
    }
  }
  const { pw } = kindIndex();
  const top = Math.max(0, ...out.filter((a) => pw.has(a)).map((a) => KIND.powers.indexOf(pw.get(a))));
  const parts = [];
  for (const ax of ['verb', 'element', 'form', 'target', 'delivery', 'body', 'mod', 'wild'])
    for (const a of [...new Set(out)].filter((x) => x.split(':')[0] === ax).sort()) {
      const id = a.slice(a.indexOf(':') + 1);
      parts.push(ax === 'mod' ? `+${id}` : ax === 'wild' ? `~${id}` : id);
    }
  const power = KIND.powers[top];
  return { atoms: out, line: parts.join(' · ') + (parts.length && power !== KIND.powers[0] ? ` [${power}]` : ''), power };
}
// END-KIND-CODE

// one entry point for the CLI / MCP: each part runs only when its args are given
export function power({ tier: t, realm, deed, level, breakthrough: bt, help, capability, place, margin, event, kind: kt } = {}) {
  const out = {};
  if (kt != null) out.kind = kind(kt);
  if (t != null) out.scale = scale(String(t).toLowerCase(), realm);
  if (deed != null) out.floor = rewardFloor(typeof deed === 'object' ? deedTier(deed) : String(deed).toLowerCase(), level);
  if (bt != null) out.breakthrough = breakthrough(bt, help, capability);
  if (place != null) out.find = find(place, margin);
  if (event != null) out.event = eventSize(event);
  return out;
}
