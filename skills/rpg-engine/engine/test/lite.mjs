#!/usr/bin/env node
// lite.mjs — Lite helpers vs the apps' parity vectors (cases copied from python/rpgtui/data/*_vectors.json).
import assert from 'node:assert/strict';
import * as L from '../lib/lite.mjs';
import { TOOLS } from '../api.mjs';

// quests_vectors.json: band [keep, rank, size%, level, want], clamp [proposed, lo, hi, want], day_keep
for (const [k, r, p, lv, want] of [[3, 1, 100, 'fair', [6, 15]], [3, 1, 80, 'gentle', [4, 12]], [3, 5, 130, 'brutal', [365, 975]],
  [70, 3, 110, 'fair', [924, 2310]], [1, 1, 100, 'fair', [2, 5]]]) assert.deepEqual(L.band(k, r, p, lv), want, `band ${k},${r}`);
for (const [p, lo, hi, want] of [[null, 6, 15, 10], [500, 6, 15, 15], [1, 6, 15, 6], [9, 6, 15, 9], [0, 4, 12, 4]])
  assert.equal(L.clampReward(p, lo, hi), want, `clamp ${p}`);
for (const [e, want] of Object.entries({ tribal: 2, medieval: 3, wuxia: 2, modern: 70, scifi: 25, 'medieval+scifi': 3 }))
  assert.equal(L.dayKeep(L.era(e)), want, `day_keep ${e}`);

// trade_vectors.json: tier, rep_price [base, standing, want]
for (const [v, want] of [[-100, 'hated'], [-60, 'hated'], [-59, 'hostile'], [-29, 'unfriendly'], [-9, 'neutral'], [9, 'neutral'],
  [10, 'friendly'], [30, 'honored'], [59, 'honored'], [60, 'revered'], [100, 'revered']]) assert.equal(L.tier(v), want, `tier ${v}`);
for (const [b, v, want] of [[100, 0, 100], [100, 100, 75], [100, -100, 125], [6, 40, 5], [1, 100, 1], [60, -37, 66], [7, 13, 7], [1000, 1, 998]])
  assert.equal(L.repPrice(b, v), want, `rep_price ${b},${v}`);

// loot_vectors.json clamp
for (const [stats, rar, want] of [[{ Archery: 3, stealth: '+1', bow: 1 }, 'rare', [[['archery', 1], ['stealth', 1]], true]],
  [{ attack: 5 }, 'common', [[], true]], [{ a: 2, b: 2, c: 2, d: 2 }, 'legendary', [[['a', 2], ['b', 2]], true]],
  [{ luck: -2, lore: 0, perception: 'two' }, 'epic', [[], true]], ['not a dict', 'uncommon', [[], false]]])
  assert.deepEqual(L.clampStats(stats, rar), want, `clamp_stats ${rar}`);

// a medieval village sword, neutral standing, rank-2 merchant: base 1x25x1x80% = 20, floor 70% = 14
const p = L.price({ era: 'medieval', size: 'village', class: 'weapon' });
assert.deepEqual([p.base, p.floor, p.price, p.tier], [20, 14, 20, 'neutral']);
assert.equal(L.price({ era: 'medieval', size: 'village', class: 'weapon', standing: -100 }).price, 25);
assert.deepEqual([L.haggle({ price: 20, floor: 14, total: 9, opp: 7 }).price, L.haggle({ price: 20, floor: 14, total: 7, opp: 7 }).degree],
  [18, 'complication']);
assert.equal(L.haggle({ price: 15, floor: 14, degree: 'exceptional success' }).price, 14, 'floor-bound');
// travel: 600 min on a horse (200%) = 300; danger 2 fair = target 7; a 2d6 roll of 4 (margin -3) = encounter, stops halfway
const t = L.travel({ legs: [{ minutes: 600, danger: 2 }, { minutes: 120, danger: 0 }], speed: 200, rolls: [4] });
assert.deepEqual([t.legs[0].minutes, t.legs[0].target, t.legs[0].result, t.minutes, t.stopped_on_road], [300, 7, 'encounter', 150, true]);
assert.equal(L.legOdds(7).quiet + L.legOdds(7).encounter + L.legOdds(7).ambush, 100);
assert.deepEqual(L.reward({ era: 'medieval', size: 'village', rank: 1, proposed: 99 }), { coin: 'pennies', keep: 3, rank: 1, max_rank_here: 2, band: [4, 12], reward: 12 });
// rewards_vectors.json: deed tiers + floors x dial; power: scale (skillatoms.json scale), breakthrough, find, event size
const TC = [{}, { quest_rank: 1 }, { quest_rank: 3 }, { quest_rank: 5 }, { boss: true }, { climax: true }, { depth: 5, boss: true }, { depth: 100 },
  { depth: 49 }, { days: 30 }, { days: 365 }, { quest_rank: 2, days: 8 }, { boss: 'yes' }, { depth: '100' }];
assert.deepEqual(TC.map(L.deedTier), ['minor', 'minor', 'major', 'epic', 'major', 'epic', 'major', 'legendary', 'epic', 'epic', 'legendary', 'major', 'minor', 'legendary']);
assert.deepEqual([L.deedTier({ realm: 1 }), L.deedTier({ realm: 3 }), L.deedTier({ test: 'inner' }), L.deedTier({ test: 'core' })], ['legendary', 'epic', 'major', 'epic']);
assert.deepEqual(['gentle', 'fair', 'brutal'].flatMap((lv) => ['minor', 'major', 'epic', 'legendary'].map((t) => L.rewardFloor(t, lv).dp)), [0, 4, 10, 25, 0, 4, 10, 25, 0, 5, 12, 31]);
assert.deepEqual(L.rewardFloor('legendary'), { tier: 'legendary', dp: 25, rarity: 'legendary', skill: 5, title: true });
assert.deepEqual([L.scale('mundane').factor, L.scale('heightened').factor, L.scale('supernatural', 1).factor, L.scale('mythic', 3).factor, L.scale('nope').factor, L.scale('mundane', 99).realm], [1, 2, 8, 80, 1, 12]);
assert.deepEqual(L.breakthrough(2, 5, 3), { realm: 2, days: 14, dp_cost: 4, target: 9, retry_days: 7, deed: 'epic', success_pct: 72 });
assert.deepEqual([L.find('safe', 0).rarity, L.find('wild', 5).rarity, L.find('dungeon', -2).rarity, L.find('deep', -4).rarity, L.find('safe', -1).rarity], ['common', 'rare', 'uncommon', null, 'common']);
assert.deepEqual([2, 7, 8, 10, 11, 12].map(L.eventSize), ['minor', 'minor', 'major', 'major', 'epic', 'legendary']);
assert.deepEqual(Object.keys(L.power({ tier: 'mythic', deed: 'epic' })), ['scale', 'floor']);
// kind line flavour = skillatoms.validate + kind_line (python: the same words give the same atoms / line)
assert.deepEqual(L.kind(['Frost', 'spear', 'enemies', 'thrown', 'damage', 'chain lightning']).atoms,
  ['element:frost', 'form:lance', 'target:foe', 'delivery:ranged', 'verb:harm', 'element:storm']);
assert.deepEqual(L.kind(['never slips', 'wet ground', 'passive', 'self']).atoms, ['mod:sure', 'element:water', 'target:place', 'delivery:passive']);
assert.deepEqual(L.kind('glorbing'), { atoms: ['wild:glorbing'], line: '~glorbing', power: 'mundane' });
assert.deepEqual(L.kind(''), { atoms: [], line: '', power: 'mundane' });
assert.equal(L.power({ kind: ['bluff'] }).kind.line, 'deceive');
assert.equal(L.kind(['harm', 'frost', 'lance', 'foe', 'ranged', 'chained']).line, 'harm · frost · lance · foe · ranged · +chained [heightened]');
assert.equal(L.kind(['never slips', 'wet ground', 'passive', 'self']).line, 'water · place · passive · +sure');
for (const k of ['price', 'reward', 'loot', 'travel', 'haggle', 'power']) assert.ok(TOOLS[k], `engine tool ${k}`);
console.log('lite: all checks pass');
