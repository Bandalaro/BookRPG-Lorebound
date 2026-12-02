#!/usr/bin/env node
// selftest.mjs — assert-based checks for the Node layer. No framework.
// Builds throwaway fixture saves in a temp dir, asserts validate catches seeded bugs
// and passes a clean save, then cleans up. Exit 0 = all pass.
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import * as md from '../lib/md.mjs';
import { validate } from '../lib/validate.mjs';
import * as proj from '../lib/project.mjs';
import * as prng from '../lib/prng.mjs';
import * as res from '../lib/resolution.mjs';
import * as clocks from '../lib/clocks.mjs';
import { buildGraph, knows, normalizeQuery, nodeKind, factId, loadAliases, canonId, extractEntities, deriveEdges } from '../lib/graph.mjs';
import * as recall from '../lib/recall.mjs';
import * as api from '../api.mjs';
import { readFileSync } from 'node:fs';

let root;
try {
  root = mkdtempSync(join(tmpdir(), 'rpg-selftest-'));

  // --- md core ---
  const tbl = `| field | value |\n|---|---|\n| save_revision | 12 |\n| last_turn | 0012 |\n`;
  const t = md.parseTables(tbl);
  assert.equal(t.length, 2, 'parseTables rows');
  assert.equal(md.pick(t[0], md.KEY), 'save_revision');
  const colon = md.colonFields('world_date: Year 1, Day 2\nsave_revision: 9\n# heading: nope\n');
  assert.deepEqual(colon.find(([k]) => k === 'save_revision'), ['save_revision', '9'], 'colon parse');
  assert.equal(md.colonFields('# heading: nope').length, 0, 'headings skipped');
  assert.equal(md.asInt('patchwork-sync-7'), 7, 'asInt extracts digits');
  assert.equal(md.newestTag('a [T0003] b T0009 c'), 9, 'newestTag');

  // --- clean save passes ---
  const clean = join(root, 'clean');
  mkdirSync(join(clean, 'TURNS'), { recursive: true });
  for (let n = 1; n <= 3; n++) writeFileSync(join(clean, 'TURNS', `T000${n}.md`), `# T000${n}\n`);
  writeFileSync(join(clean, 'STATE.md'), 'save_revision: 3\nlast_turn: 0003\nengine_version: 0.11\n');
  writeFileSync(join(clean, 'KNOWLEDGE.md'), '| owner | content | class | turn |\n|---|---|---|---|\n| npc:a | saw the gate | actor-known | T0002 |\n');
  writeFileSync(join(clean, 'JOURNAL.md'), '| event | turn |\n|---|---|\n| arrived | T0003 |\n');
  writeFileSync(join(clean, 'THREADS.md'), '| id | status | hook | turn |\n|---|---|---|---|\n| x | open | hook | T0003 |\n');
  let r = validate(clean);
  assert.equal(r.errors.length, 0, 'clean save has no errors: ' + JSON.stringify(r.errors));

  // --- seeded bugs are caught ---
  const bad = join(root, 'bad');
  mkdirSync(join(bad, 'TURNS'), { recursive: true });
  mkdirSync(join(bad, 'nested', 'TURNS'), { recursive: true });
  for (const n of [1, 2, 4]) writeFileSync(join(bad, 'TURNS', `T000${n}.md`), `# T000${n}\n`); // gap at 3
  writeFileSync(join(bad, 'nested', 'TURNS', 'T0005.md'), '# misfiled\n');                      // misfiled + gap view
  writeFileSync(join(bad, 'STATE.md'),
    'save_revision: patchwork-sync-2\nlast_turn: 0002\nengine_version: 0.09\nworld_date: D1\nworld_date: D2\n');  // non-numeric sr, dup key, bad version
  writeFileSync(join(bad, 'KNOWLEDGE.md'), '| owner | content | class | turn |\n|---|---|---|---|\n| npc:a | secret | mystery | T0002 |\n'); // bad class
  writeFileSync(join(bad, 'JOURNAL.md'), '| event | turn |\n|---|---|\n| orphan row |\n');       // missing provenance
  r = validate(bad);
  {
    // misfiled turns: project-root TURNS/ + misspelt-slug sibling are warned about, once
    const proj = join(root, 'strayproj');
    for (const rel of ['games/real-slug/TURNS/T0001.md', 'games/real-slug/CAMPAIGN.md', 'TURNS/T0007.md', 'TURNS/T0009.md',
      'games/reel-slug/TURNS/0003.md', 'games/other/CAMPAIGN.md', 'games/other/TURNS/T0001.md', 'games/.backups/real-slug/TURNS/T0001.md']) {
      mkdirSync(join(proj, rel, '..'), { recursive: true });
      writeFileSync(join(proj, rel), '# x');
    }
    const mis = validate(join(proj, 'games', 'real-slug')).warnings.filter((w) => w.startsWith('misfiled turns'));
    assert.deepEqual(mis, ['misfiled turns: 3 turn file(s) outside any campaign folder (e.g. TURNS/T0007.md, TURNS/T0009.md, games/reel-slug/TURNS/0003.md) — written to the project root or a misspelt slug; they belong in games/<slug>/TURNS/']);
    assert.ok(!r.warnings.some((w) => w.includes('misfiled turns')), 'no stray warning outside a games/ layout');
  }
  const joined = r.errors.join(' | ');
  assert.ok(/numbering gaps/.test(joined), 'detects gap: ' + joined);
  assert.ok(/misfiled turn file/.test(joined), 'detects misfiled: ' + joined);
  assert.ok(/hard-single field 'world_date'/.test(joined), 'detects dup key: ' + joined);
  assert.ok(/engine_version/.test(joined), 'detects version gate: ' + joined);
  assert.ok(/default-deny|not one of/.test(joined), 'detects bad class: ' + joined);
  assert.ok(/provenance/.test(joined), 'detects orphan row: ' + joined);
  assert.ok(/save_revision is non-numeric/.test(joined), 'detects non-numeric save_revision: ' + joined);
  assert.ok(r.errors.length >= 6, 'multiple errors: ' + r.errors.length);

  // --- M-5 regression: a `| - |` data row must NOT be read as a table separator ---
  assert.equal(md.parseTables('| id | status |\n|---|---|\n| - | active |\n| x | open |\n').length, 2, 'bare-dash data row not a separator');

  // --- project (Bookkeeper, read-only derive/compare) ---
  const env = `# T0002\n\n## Envelope\nmode: DIALOGUE\nworld_time_after: Year 812, Day 7\nposition: Keep, entrance hall\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| add | world | a fact [T0002] |\n\n## Close\nsave_revision: 2\n`;
  const pe = proj.parseEnvelope(env, 2);
  assert.equal(pe.env.world_time_after, 'Year 812, Day 7', 'envelope world_time_after');
  assert.equal(pe.close.save_revision, '2', 'close save_revision');
  assert.equal(pe.deltas.length, 1, 'one delta parsed');
  assert.equal(pe.deltas[0].turn, 'T0002', 'delta carries turn id');

  const proot = join(root, 'proj');
  mkdirSync(join(proot, 'TURNS'), { recursive: true });
  writeFileSync(join(proot, 'TURNS', 'T0001.md'), '# T0001\n\n## Envelope\nworld_time_after: Year 812, Day 1\nposition: nursery\n\n## Close\nsave_revision: 1\n');
  writeFileSync(join(proot, 'TURNS', 'T0002.md'), env);
  // STATE lags the turn log (stale world_date + string save_revision)
  writeFileSync(join(proot, 'STATE.md'), 'last_turn: 0002\nsave_revision: sync-9\nworld_date: Year 812, Day 1\nposition: nursery\n');
  const c = proj.compare(proot);
  const fields = c.drift.map((x) => x.field);
  assert.ok(fields.includes('world_date'), 'detects stale world_date: ' + JSON.stringify(c.drift));
  assert.ok(fields.includes('position'), 'detects stale position');
  assert.ok(fields.includes('save_revision'), 'detects save_revision drift');
  assert.equal(c.derived.world_date, 'Year 812, Day 7', 'derives latest world_date');

  // matching STATE → no drift
  writeFileSync(join(proot, 'STATE.md'), 'last_turn: 0002\nsave_revision: 2\nworld_date: Year 812, Day 7\nposition: Keep, entrance hall\n');
  assert.equal(proj.compare(proot).drift.length, 0, 'clean STATE has no drift');

  // --- Phase 22: replayAll (full-op-log fold + gated STATE canon write + disposable cache) ---
  // proot has a 2-turn log; its STATE currently matches (set clean at end of the project block above).
  const foldLog = proj.foldLog([proj.parseEnvelope(env, 2)]);
  assert.ok(foldLog.byTarget.world && foldLog.byTarget.world[0].turn === 'T0002', 'foldLog keys ops by target with provenance');
  assert.deepEqual(proj.foldLog([proj.parseEnvelope(env, 2)]), foldLog, 'foldLog is deterministic');
  // reintroduce drift, then replay --write must rebuild STATE (backup-first) + a disposable cache
  writeFileSync(join(proot, 'STATE.md'), 'last_turn: 0002\nsave_revision: sync-9\nworld_date: Year 812, Day 1\nposition: nursery\n');
  const dryR = proj.replayAll(proot, { write: false });
  assert.ok(dryR.dryRun && dryR.state.changed && dryR.ops >= 1, 'replay dry-run reports STATE drift + op count, writes nothing');
  assert.ok(md.read(join(proot, 'STATE.md')).includes('sync-9'), 'replay dry-run did NOT modify STATE');
  const wroteR = proj.replayAll(proot, { write: true });
  assert.ok(wroteR.state.backup && existsSync(wroteR.cache), 'replay --write backs up STATE + writes .cache/replay.json');
  assert.equal(proj.compare(proot).drift.length, 0, 'after replay --write, STATE matches the op log');
  // idempotent: a second replay on the now-clean log is a STATE no-op (byte-identical)
  const stateAfter = md.read(join(proot, 'STATE.md'));
  const replay2 = proj.replayAll(proot, { write: true });
  assert.ok(!replay2.state.changed, 'replay is idempotent — clean log → STATE no-op');
  assert.equal(md.read(join(proot, 'STATE.md')), stateAfter, 'idempotent replay leaves STATE byte-identical');
  // §7: never fabricates fiction ledgers — derivedLedgers is a read-only report; no KNOWLEDGE.md is invented
  assert.ok(replay2.derivedLedgers && typeof replay2.derivedLedgers === 'object', 'replay reports derived ledgers');
  assert.ok(!existsSync(join(proot, 'KNOWLEDGE.md')), 'replay NEVER writes a ledger the op log does not specify (§7)');

  // --- Phase 22 BOOK-02…08: deriveLedgers renders every fiction ledger from structured ops + round-trip ---
  const derive = await import('../lib/derive.mjs');
  const byT = {
    'knowledge:npc:bai': [{ op: 'add', value: 'content=the gate is open; class=character-known', turn: 'T0007' }],
    'relationship:npc:bai->@protagonist': [{ op: 'set', value: 'affection=0.6; trust=0.5', turn: 'T0007' }],
    'marriage:npc:bai+npc:lio': [{ op: 'set', value: '', turn: 'T0009' }],
    'thread:red-thread': [{ op: 'set', value: 'status=open; hook=find the weaver', turn: 'T0003' }],
    world: [{ op: 'add', value: 'subject=gate; fact=the gate stands open; class=player-visible', turn: 'T0002' },
      { op: 'add', value: 'subject=gate; fact=the gate is sealed; class=player-visible', turn: 'T0008' }],
    journal: [{ op: 'add', value: 'event=bai greeted the party; impact=4; reps=1', turn: 'T0007' }],
    'scene:gatehouse': [{ op: 'set', value: 'status=active; local_day=3; position=the arch', turn: 'T0007' }],
    'front:bai-courts-lio': [{ op: 'advance', value: 'tag=love; stage=courting; clock=2; max=4', turn: 'T0009' }],
  };
  const led = derive.deriveLedgers(byT);
  assert.ok(['KNOWLEDGE.md', 'RELATIONSHIPS.md', 'THREADS.md', 'WORLD.md', 'JOURNAL.md', 'SCENES.md', 'FRONTS.md'].every((f) => led[f]),
    'all 7 ledgers rendered: ' + Object.keys(led).join(','));
  assert.deepEqual(derive.deriveLedgers(byT), led, 'deriveLedgers is deterministic (round-trip idempotent)');
  assert.ok(/npc:bai.*npc:lio/s.test(led['RELATIONSHIPS.md']) && /npc:lio.*npc:bai/s.test(led['RELATIONSHIPS.md']), 'marriage writes reciprocal edges (BOOK-06)');
  assert.ok(/gate.*the gate stands open.*T0002.*T0008/s.test(led['WORLD.md']), 'superseded world fact gets valid_to (BOOK-07)');
  assert.ok(/find the weaver/.test(led['THREADS.md']), 'thread rendered');
  assert.ok(/courting/.test(led['FRONTS.md']), 'front stage rendered (BOOK-02)');
  assert.ok(/0\.\d\d/.test(led['JOURNAL.md']), 'journal salience computed (BOOK-05)');

  // --- prng: deterministic + replayable ---
  const s = prng.seedFrom('ashes-of-regression');
  assert.deepEqual(prng.roll(s, 0, 2, 6).dice, prng.roll(s, 0, 2, 6).dice, 'same seed+cursor → same roll');
  const r0 = prng.roll(s, 0, 2); assert.equal(r0.nextCursor, 2, 'cursor advances by dice drawn');
  assert.ok(prng.roll(s, 0, 2).dice.every((d) => d >= 1 && d <= 6), '2d6 in range');
  // continuing from nextCursor equals rolling 4 at once (stream continuity)
  assert.deepEqual([...prng.roll(s, 0, 2).dice, ...prng.roll(s, 2, 2).dice], prng.roll(s, 0, 4).dice, 'cursor continuity');

  // --- resolution math ---
  assert.equal(res.degreeOf(5), 'exceptional');
  assert.equal(res.degreeOf(0), 'full');
  assert.equal(res.degreeOf(-2), 'partial');
  assert.equal(res.degreeOf(-4), 'failure');
  assert.equal(res.check({ dice: 8, capability: 3, situational: -1, T: 10 }).margin, 0, 'margin = result - T');
  assert.equal(res.harm({ raw: 2, resistance: 5, pressure: 0 }), 0, 'harm clamps at 0');
  assert.equal(res.advancementCost('skill', 2), 6, 'skill cost 2+2r');
  assert.equal(res.advancementCost('ability', 2), 14, 'ability tier');
  assert.equal(res.afford('attribute', 0, 5).ok, false, 'cannot afford');

  // --- clocks ---
  assert.deepEqual(clocks.advanceClock({ clock: 4, max: 5 }), { clock: 5, matured: true }, 'matures at max');
  assert.equal(clocks.needDrift('low', 8, 4), 'high', 'need drifts two tiers in 8 turns');
  assert.equal(clocks.desperationEligible({ needTiers: { safety: 'high' }, turnsSinceLastMoved: 3, turnsSinceLastDesperate: 5 }), true, 'desperation fires');
  assert.equal(clocks.desperationEligible({ needTiers: { safety: 'high' }, turnsSinceLastMoved: 2, turnsSinceLastDesperate: 5 }), false, 'dwell blocks');
  assert.equal(clocks.comfortZone({ curveStaticTurns: 12, arcStaticTurns: 12, frontMaturedOrOpenedInWindow: false }), true, 'comfort-zone hot');
  assert.equal(clocks.rewardFamine({ comfortWindow: true, bankedGainInWindow: false }), true, 'reward famine');
  assert.equal(clocks.moveVarietyOk('x', ['x', 'y']), false, 'move repeat blocked');
  assert.equal(clocks.timelineAdvance({ day_cursor: 10, rate: 60, elapsed: 2 }), 130, 'timeline advance');

  // --- Phase 20 famine-gates: each lazy-default sink has a deterministic detector ---
  assert.equal(clocks.rewardStarved({ turnsSinceFavorable: 5 }), true, 'reward famine fires at threshold');
  assert.equal(clocks.rewardStarved({ turnsSinceFavorable: 4 }), false, 'reward not starved below threshold');
  assert.equal(res.medianDrift(['partial', 'partial', 'partial']), true, 'median drift on 3 partials');
  assert.equal(res.medianDrift(['partial', 'full', 'partial']), false, 'median drift needs an unbroken run');
  assert.equal(res.medianDrift(['partial', 'partial']), false, 'median drift needs >= run samples');
  assert.equal(clocks.lateralTickStreak({ recentCategories: ['tick', 'tick', 'tick'] }), true, 'lateral-tick streak');
  assert.equal(clocks.lateralTickStreak({ recentCategories: ['tick', 'reveal', 'tick'] }), false, 'varied moves ok');
  assert.equal(clocks.paperOnlyAdvance({ frontMovedThisTurn: true, frontCitedInNarration: false }), true, 'paper-only advance');
  assert.equal(clocks.paperOnlyAdvance({ frontMovedThisTurn: true, frontCitedInNarration: true }), false, 'cited front ok');
  assert.equal(clocks.npcInitiativeFamine({ bonded: true, present: true, turnsSinceSubject: 3 }), true, 'bonded present NPC initiative famine');
  assert.equal(clocks.npcInitiativeFamine({ bonded: false, present: true, turnsSinceSubject: 9 }), false, 'non-bonded NPC exempt');
  assert.equal(clocks.npcInitiativeFamine({ bonded: true, present: false, turnsSinceSubject: 9 }), false, 'absent NPC exempt');
  assert.equal(clocks.worldsimDrift({ turnsSinceLifeEvent: 12 }), true, 'worldsim drift fires');
  assert.equal(clocks.worldsimDrift({ turnsSinceLifeEvent: 11 }), false, 'worldsim ok below threshold');
  assert.equal(clocks.desperationOverdue({ eligible: true, turnsEligible: 2 }), true, 'desperation overdue must fire');
  assert.equal(clocks.desperationOverdue({ eligible: false, turnsEligible: 9 }), false, 'not eligible → not overdue');
  const famine = clocks.famineReport({ reward: { turnsSinceFavorable: 6 }, degrees: ['partial', 'partial', 'partial'], npc: { bonded: true, present: true, turnsSinceSubject: 4 } });
  assert.ok(famine.includes('reward-famine') && famine.includes('median-drift') && famine.includes('npc-initiative-famine'), 'famineReport aggregates fired signals: ' + famine.join(','));
  assert.deepEqual(clocks.famineReport({}), [], 'no famine signals fire on empty input');

  // --- graph firewall ---
  const g = join(root, 'graph');
  mkdirSync(g, { recursive: true });
  writeFileSync(join(g, 'KNOWLEDGE.md'), '| owner | content | class | turn |\n|---|---|---|---|\n| npc:bai | the red thread | actor-known | T0007 |\n| | a public fact | player-visible | T0001 |\n');
  writeFileSync(join(g, 'RELATIONSHIPS.md'), '| source | target | trust | turn |\n|---|---|---|---|\n| npc:bai | @protagonist | 0.6 | T0007 |\n');
  writeFileSync(join(g, 'STATE.md'), 'active_branch: main\n');
  const graph = buildGraph(g);
  assert.equal(knows(graph, 'npc:bai', 'red thread'), true, 'holder knows owned fact');
  assert.equal(knows(graph, 'npc:other', 'red thread'), false, 'non-holder does not know');
  assert.equal(graph.knows.length, 1, 'holderless row excluded from who-knows');
  assert.equal(graph.relationships.length, 1, 'relationship edge parsed');

  // --- deterministic graph core (parity with python/rpgtui/memory/graph.py + Rust port) ---
  // node kinds, incl. @place vs @actor split and loc prefix
  assert.equal(nodeKind('@protagonist'), 'actor', 'PC @ is actor');
  assert.equal(nodeKind('@loc'), 'place', 'other @ is place');
  assert.equal(nodeKind('@room-307'), 'place', 'bare @place marker');
  assert.equal(nodeKind('npc:x'), 'actor', 'npc: is actor');
  assert.equal(nodeKind('tower:003'), 'tower', 'prefix kind preserved');
  assert.equal(nodeKind('loc:merrow-house'), 'place', 'loc: is place');
  assert.equal(nodeKind('fact:abc'), 'fact', 'fact node');
  assert.equal(nodeKind('turn:0042'), 'turn', 'turn node');

  // SHA-256 content-addressed fact id: stable, normalized, 12-hex (agrees with Python/Rust)
  const fid = factId('the  raven over tower:003 is an omen');
  assert.match(fid, /^fact:[0-9a-f]{12}$/, 'fact id shape');
  assert.equal(factId('The RAVEN over tower:003 is an omen'), fid, 'normalize: case + whitespace insensitive');
  assert.equal(factId('a raven over tower:003 is an omen'), fid, 'leading article stripped identically');
  assert.notEqual(factId('the raven over tower:003 is an omen.'), fid, 'punctuation is significant (lexical, not semantic)');

  // alias canonicalization + display-name resolution
  const ga = join(root, 'graph-alias');
  mkdirSync(ga, { recursive: true });
  writeFileSync(join(ga, 'NPCS.md'), '## npc:nella-saye [T0000]\n| field | value |\n|---|---|\n| identity | Nella Saye; age 16; artifactor |\n');
  writeFileSync(join(ga, 'CHARACTER.md'), '| field | value |\n|---|---|\n| name | Rian Voss |\n');
  const al = loadAliases(ga);
  assert.equal(canonId('@nella-saye', al), 'npc:nella-saye', '@alias merges to npc id');
  assert.equal(canonId('@loc', al), '@loc', 'non-npc @token stays a place');
  assert.equal(canonId('@player', al), '@protagonist', 'PC alias canonicalizes');
  const ents = extractEntities('Nella met Rian at 06:12 near tower:003.', al);
  assert.ok(ents.includes('npc:nella-saye'), 'display name -> npc id');
  assert.ok(ents.includes('@protagonist'), 'PC name -> @protagonist');
  assert.ok(ents.includes('tower:003') && !ents.some((e) => /^\d/.test(e)), 'id token kept, time 06:12 not an entity');

  // derive_edges: content-hash shares a fact node across owners; fact mentions its entities;
  // thread mentions entities not itself; turn mentions; determinism (sorted + pure)
  const kedges = deriveEdges('KNOWLEDGE.md',
    null,
    '| owner | content | class | turn |\n|---|---|---|---|\n'
    + '| npc:elias-renn | The raven over tower:003 is an omen. | actor-known | T0007 |\n'
    + '| @protagonist | The raven over tower:003 is an omen. | gm-secret | T0008 |\n');
  const knowsE = kedges.filter((e) => e.type === 'knows');
  assert.equal(knowsE.length, 2, 'two knows edges');
  assert.equal(knowsE[0].dst, knowsE[1].dst, 'identical fact shares one node');
  assert.deepEqual(new Set(knowsE.map((e) => e.cls)), new Set(['actor-known', 'gm-secret']), 'classes preserved');
  assert.ok(kedges.some((e) => e.type === 'mentions' && e.dst === 'tower:003'), 'fact mentions its tower');
  const tedges = deriveEdges('TURNS/T0042.md', 42, 'At 06:12 npc:elias-renn met @protagonist near tower:003.');
  assert.deepEqual(new Set(tedges.map((e) => e.dst)), new Set(['npc:elias-renn', '@protagonist', 'tower:003']), 'turn mentions, time excluded');
  assert.ok(tedges.every((e) => e.src === 'turn:0042'), 'turn src zero-padded');
  assert.deepEqual(deriveEdges('KNOWLEDGE.md', null,
    '| owner | content | class | turn |\n|---|---|---|---|\n| npc:elias-renn | The raven over tower:003 is an omen. | actor-known | T0007 |\n| @protagonist | The raven over tower:003 is an omen. | gm-secret | T0008 |\n'),
    kedges, 'derive is pure/deterministic');

  // --- reconcileState (Bookkeeper write-half): dry-run safe, write fixes drift + backs up ---
  const stateBefore = md.read(join(proot, 'STATE.md'));  // proot currently has clean (matching) STATE
  // reintroduce drift
  writeFileSync(join(proot, 'STATE.md'), 'last_turn: 0002\nsave_revision: sync-9\nworld_date: Year 812, Day 1\nposition: nursery\n');
  const dry = proj.reconcileState(proot, { write: false });
  assert.ok(dry.changed && dry.dryRun, 'dry-run reports changes');
  assert.equal(md.read(join(proot, 'STATE.md')).includes('sync-9'), true, 'dry-run did NOT modify the file');
  const wrote = proj.reconcileState(proot, { write: true });
  assert.ok(wrote.changed && !wrote.dryRun && wrote.backup, 'write reports backup');
  assert.ok(existsSync(join(proot, 'STATE.md.bak')), 'backup file created');
  assert.equal(proj.compare(proot).drift.length, 0, 'after reconcile, no drift remains');
  assert.ok(md.read(join(proot, 'STATE.md')).includes('save_revision: 2'), 'save_revision corrected');
  void stateBefore;

  // --- recall helpers ---
  const rows = [
    { class: 'player-visible', branch: 'main', _row: 'a' },
    { class: 'gm-secret', branch: 'main', _row: 'b' },
    { class: 'actor-known', holder: 'npc:x', branch: 'main', _row: 'c' },
    { class: 'character-known', branch: 'rebirth-1', _row: 'd superseded' },
  ];
  assert.equal(recall.classFilter(rows).length, 2, 'default-deny keeps player-visible+character-known, drops gm-secret + non-owned actor-known');
  assert.equal(recall.classFilter(rows, { actorId: 'npc:x', allowed: ['player-visible', 'character-known', 'actor-known'] }).length, 3, 'owner sees actor-known');
  assert.equal(recall.branchFilter(rows, { active: 'main' }).length, 3, 'branch filter excludes sibling');
  assert.equal(recall.dropSuperseded(rows).length, 3, 'superseded dropped');
  assert.equal(recall.salience({ impact: 10, reps: 5 }) <= 1, true, 'salience capped');
  assert.ok(recall.decayed(1, 0) > recall.decayed(1, 11), 'older memory decays');
  const reached = recall.graphWalk([{ from: 'a', to: 'b' }, { from: 'b', to: 'c' }], ['a'], { maxHops: 8 });
  assert.deepEqual(reached, ['b', 'c'], 'graph walk reaches 2 hops');
  const trimmed = recall.budgetTrim([
    { tier: 'authority', items: [{ text: 'x'.repeat(10) }] },
    { tier: 'supporting', items: [{ text: 'y'.repeat(9000) }] },
  ], { maxChars: 6000, required: ['authority'] });
  assert.ok(trimmed.omitted.includes('supporting') && trimmed.chars <= 6000, 'budget drops lowest tier');

  // --- archive detection ---
  const arc = join(root, 'arc');
  mkdirSync(join(arc, 'TURNS'), { recursive: true });
  for (let n = 1; n <= 3; n++) writeFileSync(join(arc, 'TURNS', `T000${n}.md`), '#\n');
  writeFileSync(join(arc, 'STATE.md'), 'last_turn: 0003\n');
  writeFileSync(join(arc, 'THREAD-DUMP.txt'), 'z'.repeat(150 * 1024));  // bloat, non-canonical
  const archive = await import('../lib/archive.mjs');
  const ar = archive.report(arc);
  assert.equal(ar.loose.count, 3, 'counts loose turns');
  assert.ok(ar.bloat.some((b) => b.file === 'THREAD-DUMP.txt'), 'flags bloat file');

  // --- recall.assemble() (file-reading packet builder; read-only) ---
  const rc = join(root, 'recall-assemble');
  mkdirSync(join(rc, 'TURNS'), { recursive: true });
  writeFileSync(join(rc, 'STATE.md'), 'active_branch: main\nposition: Keep, entrance hall\npresent: npc:bai, @protagonist\n');
  writeFileSync(join(rc, 'KNOWLEDGE.md'),
    '| owner | content | class | turn |\n|---|---|---|---|\n'
    + '| npc:bai | the red thread | actor-known | T0007 |\n'      // owned by present npc, but actor-known (needs actorId)
    + '| npc:bai | the gate is open | character-known | T0007 |\n' // present + allowed class -> in packet
    + '| npc:ghost | a hidden plot | gm-secret | T0007 |\n');       // gm-secret -> NEVER in packet
  writeFileSync(join(rc, 'RELATIONSHIPS.md'), '| source | target | turn |\n|---|---|---|\n| npc:bai | @protagonist | T0007 |\n');
  writeFileSync(join(rc, 'JOURNAL.md'), '| event | turn |\n|---|---|\n| npc:bai greeted the party | T0007 |\n');
  const before = md.read(join(rc, 'STATE.md'));
  const packet = recall.assemble(rc);
  assert.equal(md.read(join(rc, 'STATE.md')), before, 'assemble is read-only (STATE untouched)');
  assert.equal(packet.focus, 'Keep, entrance hall', 'focus from first present field');
  assert.ok(packet.present.includes('npc:bai'), 'present entities parsed');
  const known = packet.tiers.find((t) => t.tier === 'known')?.items.map((i) => i.text).join(' | ') || '';
  assert.ok(/gate is open/.test(known), 'character-known fact in packet');
  assert.ok(!/red thread/.test(known), 'actor-known not in packet without actorId');
  assert.ok(!/hidden plot/.test(known), 'gm-secret NEVER in packet (default-deny)');
  const support = packet.tiers.find((t) => t.tier === 'supporting')?.items.map((i) => i.text).join(' | ') || '';
  assert.ok(/greeted the party/.test(support), 'lexical grep surfaces present-entity line');
  assert.deepEqual(recall.assemble(rc).tiers, packet.tiers, 'assemble deterministic');

  // --- Phase 21 recall precision: exact callback beats faded/repeated generic (RECALL-02) ---
  const ranked = recall.rankMemories([
    { text: 'a generic recent note', monthsSince: 0, reps: 9 },           // recent + heavily repeated
    { text: 'the pocket watch Nella made', monthsSince: 20, reps: 0 },    // old, once — but an exact callback
  ], ['pocket watch']);
  assert.equal(ranked[0].text, 'the pocket watch Nella made', 'exact callback outranks faded/repeated generic');
  assert.equal(ranked[0]._match, true, 'callback match flagged');
  // (RECALL-03) a present entity absent last turn arrives with its sensory signature
  writeFileSync(join(rc, 'NPCS.md'), '## npc:bai [T0001]\ntemperament: [ wry, guarded ]\nexpression: taps two fingers when thinking\nspeaks_about: [ the red thread, old debts ]\n');
  const ret = recall.assemble(rc, { prevPresent: ['@protagonist'] });    // bai was ABSENT last turn
  const retTier = ret.tiers.find((t) => t.tier === 'returning');
  assert.ok(retTier && retTier.items.some((i) => /taps two fingers/.test(i.text)), 'returning NPC emits sensory signature');
  assert.ok(ret.returning.includes('npc:bai'), 'returning list names the entity');
  const ret2 = recall.assemble(rc, { prevPresent: ['npc:bai', '@protagonist'] }); // bai was present → not returning
  assert.ok(!(ret2.tiers.find((t) => t.tier === 'returning')?.items.length), 'no returning row when NPC was present last turn');
  assert.ok(!recall.assemble(rc).tiers.find((t) => t.tier === 'returning'), 'no returning tier without prevPresent (backward-compatible)');

  // --- famine EXECUTION layer: connects Phase-20 detectors + Phase-21 assemble + Phase-22 foldLog ---
  const fam = join(root, 'famine');
  mkdirSync(join(fam, 'TURNS'), { recursive: true });
  for (let n = 1; n <= 14; n++) writeFileSync(join(fam, 'TURNS', `T${String(n).padStart(4, '0')}.md`),
    `# T${String(n).padStart(4, '0')}\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| add | world | a quiet fact [T${String(n).padStart(4, '0')}] |\n`);
  writeFileSync(join(fam, 'STATE.md'), 'last_turn: 0014\npresent: npc:bai\n');
  const famineMod = await import('../lib/famine.mjs');
  const fs1 = famineMod.famineScan(fam);
  assert.ok(fs1.fired.includes('worldsim-drift') && fs1.fired.includes('reward-famine'), 'famineScan fires worldsim+reward on a barren 14-turn log: ' + fs1.fired.join(','));
  assert.ok(fs1.insufficient.some((s) => /paper-only/.test(s)), 'famineScan flags untaggable signals, never fabricates them (§7)');
  assert.ok(fs1.present.includes('npc:bai'), 'famineScan connects to Phase-21 assemble (present cast)');
  writeFileSync(join(fam, 'TURNS', 'T0014.md'),
    '# T0014\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| set | relationship:bai | married to protagonist [T0014] |\n| add | world | DP reward banked [T0014] |\n');
  const fs2 = famineMod.famineScan(fam);
  assert.ok(!fs2.fired.includes('worldsim-drift') && !fs2.fired.includes('reward-famine'), 'a recent life-event + reward clears both famines: ' + fs2.fired.join(','));
  // a fully-tagged save EXECUTES the previously-insufficient signals (median-drift, lateral-tick)
  const famT = join(root, 'famine-tagged');
  mkdirSync(join(famT, 'TURNS'), { recursive: true });
  for (let n = 1; n <= 3; n++) writeFileSync(join(famT, 'TURNS', `T000${n}.md`), `# T000${n}\n\n## Resolution\ndegree: partial\n\n## Close\nmove_category: tick\n`);
  writeFileSync(join(famT, 'STATE.md'), 'last_turn: 0003\n');
  const fsT = famineMod.famineScan(famT);
  assert.ok(fsT.fired.includes('median-drift'), 'tagged degrees fire median-drift (full execution): ' + fsT.fired.join(','));
  assert.ok(fsT.fired.includes('lateral-tick'), 'tagged move_category fires lateral-tick: ' + fsT.fired.join(','));

  // Gameplay regression: talking ABOUT a bonded NPC cannot reset initiative famine.
  const initiative = join(root, 'initiative');
  mkdirSync(join(initiative, 'TURNS'), { recursive: true });
  writeFileSync(join(initiative, 'STATE.md'), 'last_turn: 0004\nsave_revision: 4\nengine_version: 0.11\npresent: npc:bai\n');
  const initiativeTurn = (n, tag) => `# T000${n}\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| set | relationship:npc:bai->@protagonist | affection=0.7; trust=0.6 [T000${n}] |\n| add | world | subject=npc:bai; fact=hero visited npc:bai [T000${n}] |\n\n## Close\nmove_category: reveal\n${tag == null ? '' : `npc_initiative: ${tag}\n`}`;
  for (let n = 1; n <= 4; n++) writeFileSync(join(initiative, 'TURNS', `T000${n}.md`), initiativeTurn(n, 'none'));
  assert.ok(famineMod.famineScan(initiative).fired.includes('npc-initiative-famine'), 'repeated NPC mentions and affection updates do not count as initiative');
  writeFileSync(join(initiative, 'STATE.md'), 'last_turn: 0004\nsave_revision: 4\nengine_version: 0.11\npresent: npc:bai@east-wing\n');
  assert.ok(famineMod.famineScan(initiative).fired.includes('npc-initiative-famine'), 'sublocation tags do not hide a present bonded NPC');
  writeFileSync(join(initiative, 'TURNS', 'T0004.md'), initiativeTurn(4, 'npc:bai'));
  assert.ok(!famineMod.famineScan(initiative).fired.includes('npc-initiative-famine'), 'actual tagged initiative clears alarm');
  writeFileSync(join(initiative, 'TURNS', 'T0004.md'), initiativeTurn(4, null));
  const unknownInitiative = famineMod.famineScan(initiative);
  assert.ok(!unknownInitiative.fired.includes('npc-initiative-famine') && unknownInitiative.insufficient.some(s => /explicit npc_initiative/.test(s)), 'untagged legacy history is unknown, not a fabricated inactivity finding');
  writeFileSync(join(initiative, 'TURNS', 'T0004.md'), initiativeTurn(4, ''));
  assert.ok(famineMod.famineScan(initiative).insufficient.some(s => /explicit npc_initiative/.test(s)), 'empty tag is not coverage');

  const { preflight } = await import('../lib/preflight.mjs');
  const beforePreflight = readFileSync(join(clean, 'STATE.md'), 'utf8');
  const pf = preflight(clean);
  assert.equal(pf.status, 'review-required', 'clean structure still requires gameplay review');
  assert.ok(pf.structuralReady && pf.requiredReview.some(x => x.kind === 'payoff') && pf.requiredReview.some(x => x.kind === 'coverage-gap'), 'preflight joins structural, semantic and coverage checks');
  assert.equal(readFileSync(join(clean, 'STATE.md'), 'utf8'), beforePreflight, 'preflight does not mutate state');
  assert.equal(preflight(bad).status, 'blocked', 'legacy errors remain blockers');
  assert.deepEqual(preflight(clean), pf, 'preflight is deterministic');

  // --- genre fidelity: explicit brief + delivered opportunity evidence ---
  {
    const genre = join(root, 'genre');
    mkdirSync(join(genre, 'TURNS'), { recursive: true });
    writeFileSync(join(genre, 'CAMPAIGN.md'), '| field | value |\n|---|---|\n| experience_primary | combat |\n| content_rating | mature |\n');
    for (let n = 1; n <= 6; n++) writeFileSync(join(genre, 'TURNS', `T${String(n).padStart(4, '0')}.md`),
      `# T${String(n).padStart(4, '0')}\n\n## Close\nexperience_offered: puzzle, investigation\nexperience_delivered: puzzle\n`);
    writeFileSync(join(genre, 'STATE.md'), 'last_turn: 0006\nsave_revision: 6\n');
    const { experienceReport } = await import('../lib/experience.mjs');
    const gap = experienceReport(genre);
    assert.ok(gap.complete && gap.signals.some(s => s.activity === 'combat'), 'genre: six complete turns with no primary combat opportunity signals a review');
    assert.equal(gap.signals[0].signal, 'genre-opportunity-gap', 'genre: signal calls for review, not forced encounter');
    // Offered combat counts even if player chooses a different action; mature rating alone never supplies the contract.
    writeFileSync(join(genre, 'TURNS', 'T0006.md'), '# T0006\n\n## Close\nexperience_offered: combat\nexperience_delivered: recovery\n');
    const choice = experienceReport(genre);
    assert.ok(!choice.signals.some(s => s.activity === 'combat'), 'genre: offered combat plus player choice is not an opportunity gap');
    writeFileSync(join(genre, 'CAMPAIGN.md'), '| field | value |\n|---|---|\n| content_rating | mature |\n');
    const unknown = experienceReport(genre);
    assert.ok(!unknown.complete && unknown.insufficient.some(x => /experience_primary/.test(x)), 'genre: content rating cannot infer experience contract');
  }
  const withProse = proj.parseEnvelope(initiativeTurn(4, 'npc:bai') + '\n## Narration\nShe arrives carrying the broken prototype.\n', 4);
  assert.deepEqual(withProse, proj.parseEnvelope(initiativeTurn(4, 'npc:bai'), 4), 'saved narration cannot alter mechanical projection');

  // --- archive.archiveBook() write-half: dry-run / write / verify-mismatch / idempotent ---
  const wa = join(root, 'archive-write');
  mkdirSync(join(wa, 'TURNS'), { recursive: true });
  for (let n = 1; n <= 50; n++) writeFileSync(join(wa, 'TURNS', `T${String(n).padStart(4, '0')}.md`), `# T${String(n).padStart(4, '0')}\nbody ${n}\n`);
  writeFileSync(join(wa, 'STATE.md'), 'last_turn: 0050\n');
  // dry-run writes nothing
  const dryA = archive.archiveBook(wa, { write: false });
  assert.ok(dryA.changed && dryA.dryRun && dryA.moved.length === 50, 'dry-run plans the full block');
  assert.ok(existsSync(join(wa, 'TURNS', 'T0001.md')), 'dry-run did NOT move the source');
  assert.ok(!existsSync(join(wa, 'TURNS', 'book-01')), 'dry-run created no book dir');
  // write: copy+verify+delete
  const wrote2 = archive.archiveBook(wa, { write: true });
  assert.ok(wrote2.ok && !wrote2.dryRun && wrote2.moved.length === 50 && wrote2.backup, 'write moved the block + backed up');
  assert.ok(existsSync(join(wa, 'TURNS', 'book-01', 'T0050.md')), 'turn copied into book dir');
  assert.ok(!existsSync(join(wa, 'TURNS', 'T0050.md')), 'source deleted after verify');
  assert.ok(existsSync(wrote2.backup), 'backup dir exists');
  assert.equal(md.read(join(wa, 'TURNS', 'book-01', 'T0050.md')), '# T0050\nbody 50\n', 'archived bytes identical');
  // idempotent: nothing loose left
  const again = archive.archiveBook(wa, { write: true });
  assert.ok(!again.changed, 'idempotent — nothing loose to archive on re-run');
  // verify-mismatch aborts without deleting (inject a verify that always fails)
  const vm = join(root, 'archive-mismatch');
  mkdirSync(join(vm, 'TURNS'), { recursive: true });
  for (let n = 1; n <= 50; n++) writeFileSync(join(vm, 'TURNS', `T${String(n).padStart(4, '0')}.md`), `# T${String(n).padStart(4, '0')}\n`);
  const mm = archive.archiveBook(vm, { write: true, verify: () => false });
  assert.ok(!mm.ok && /verify mismatch/.test(mm.reason), 'verify mismatch aborts');
  assert.ok(existsSync(join(vm, 'TURNS', 'T0001.md')), 'source NOT deleted when verify fails');
  assert.ok(!existsSync(join(vm, 'TURNS', 'book-01', 'T0001.md')), 'bad copy cleaned up');
  assert.ok(existsSync(mm.backup), 'backup still written before abort');

  // --- B2: archive coverage — 55-turn fixture: report flags, dry-run no-op, write moves block, idempotent ---
  {
    const b2 = join(root, 'archive-55');
    mkdirSync(join(b2, 'TURNS'), { recursive: true });
    for (let n = 1; n <= 55; n++) writeFileSync(join(b2, 'TURNS', `T${String(n).padStart(4, '0')}.md`), `# T${String(n).padStart(4, '0')}\nbody ${n}\n`);
    writeFileSync(join(b2, 'STATE.md'), 'last_turn: 0055\n');
    const archMod = await import('../lib/archive.mjs');
    const rep = archMod.report(b2);
    assert.ok(rep.loose.count === 55 && rep.loose.shouldArchive, 'B2: report flags >=50 loose turns');
    // dry-run writes nothing
    const dry55 = archMod.archiveBook(b2, { write: false });
    assert.ok(dry55.dryRun && dry55.moved.length === 50, 'B2: dry-run plans the oldest 50-block');
    assert.ok(existsSync(join(b2, 'TURNS', 'T0001.md')) && !existsSync(join(b2, 'TURNS', 'book-01')), 'B2: dry-run moves nothing');
    // write moves oldest block into book-01/; oldest loose gone; >=5 remain
    const w55 = archMod.archiveBook(b2, { write: true });
    assert.ok(w55.ok && w55.moved.length === 50, 'B2: write moved the 50-block');
    assert.ok(existsSync(join(b2, 'TURNS', 'book-01', 'T0001.md')) && !existsSync(join(b2, 'TURNS', 'T0001.md')), 'B2: oldest loose files moved into book-01/');
    assert.ok(archMod.report(b2).loose.count === 5, 'B2: >=5 loose turns remain (T0051..T0055)');
    // idempotent re-run
    const again55 = archMod.archiveBook(b2, { write: true });
    assert.ok(!again55.changed, 'B2: re-run is idempotent (block 2 incomplete, nothing to move)');
  }

  // ================= B1..B10 new-behavior asserts =================

  // --- B3: normalizeQuery widens the substring firewall past trivial surface variants ---
  assert.equal(normalizeQuery('  The  Red   Thread '), 'red thread', 'normalizeQuery strips articles/ws/case');
  {
    const gn = join(root, 'graph-norm');
    mkdirSync(gn, { recursive: true });
    writeFileSync(join(gn, 'KNOWLEDGE.md'), '| owner | content | class | turn |\n|---|---|---|---|\n| npc:bai | the red thread | actor-known | T0007 |\n');
    writeFileSync(join(gn, 'STATE.md'), 'active_branch: main\n');
    const gg = buildGraph(gn);
    assert.equal(knows(gg, 'npc:bai', 'red thread'), true, 'B3: article/ws variant still matches (no false NOT-KNOWN)');
    assert.equal(knows(gg, 'npc:bai', 'THE  RED THREAD'), true, 'B3: case/whitespace variant matches');
  }

  // --- B4: assemble() respects active_branch + ancestors; a sibling branch (fork-2) is excluded ---
  {
    const br = join(root, 'branch');
    mkdirSync(join(br, 'TURNS'), { recursive: true });
    writeFileSync(join(br, 'STATE.md'), 'active_branch: fork-1\npresent: npc:bai\n');
    writeFileSync(join(br, 'KNOWLEDGE.md'),
      '| owner | content | class | turn |\n|---|---|---|---|\n'
      + '| npc:bai | the main secret | character-known | T0001 |\n'       // main — always kept
      + '| npc:bai | the fork-1 secret | character-known | T0002 @fork-1 |\n'
      + '| npc:bai | the fork-2 secret | character-known | T0003 @fork-2 |\n');
    const bp = recall.assemble(br);
    const bknown = bp.tiers.find((t) => t.tier === 'known')?.items.map((i) => i.text).join(' | ') || '';
    assert.ok(/main secret/.test(bknown), 'B4: main (ancestor) row kept on fork-1');
    assert.ok(/fork-1 secret/.test(bknown), 'B4: active-branch row kept');
    assert.ok(!/fork-2 secret/.test(bknown), 'B4: sibling fork-2 row excluded');
    assert.deepEqual(recall.assemble(br).tiers, bp.tiers, 'B4: branch recall deterministic on re-read');
  }

  // --- B5 (HIGHEST): malformed delta ops are detected, not silently dropped ---
  {
    const dv = await import('../lib/derive.mjs');
    const good = dv.parseValWithError('affection=0.5; trust=0.6');
    assert.ok(good.ok && good.fields.affection === '0.5', 'B5: well-formed op parses, no error');
    const bad = dv.parseValWithError('affection:0.5; trust=0.6');
    assert.ok(!bad.ok && bad.errors.length === 1 && bad.fields.trust === '0.6', 'B5: malformed `affection:0.5` flagged, good field still parsed');
    // replayAll surfaces it and refuses to write
    const mp = join(root, 'malformed');
    mkdirSync(join(mp, 'TURNS'), { recursive: true });
    writeFileSync(join(mp, 'TURNS', 'T0001.md'),
      '# T0001\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| set | relationship:npc:bai->@protagonist | affection:0.5 [T0001] |\n');
    writeFileSync(join(mp, 'STATE.md'), 'last_turn: 0001\nsave_revision: 1\n');
    const dryM = proj.replayAll(mp, { write: false });
    assert.ok(dryM.derivationErrors.length === 1 && /affection:0.5/.test(dryM.derivationErrors[0].part), 'B5: dry-run reports the malformed op naming the turn');
    assert.equal(dryM.derivationErrors[0].turn, 'T0001', 'B5: error names the turn');
    const wM = proj.replayAll(mp, { write: true });
    assert.ok(wM.ok === false && wM.derivationErrors.length === 1, 'B5: --write refuses when malformed ops exist');
    assert.ok(!existsSync(join(mp, '.cache')), 'B5: nothing written on refusal');
  }

  // --- B6a: active_branch pointing at no committed branch is an error ---
  {
    const abBad = join(root, 'ab-bad');
    mkdirSync(join(abBad, 'TURNS'), { recursive: true });
    writeFileSync(join(abBad, 'TURNS', 'T0001.md'), '# T0001\n');
    writeFileSync(join(abBad, 'STATE.md'), 'save_revision: 1\nlast_turn: 0001\nactive_branch: ghost-fork\n');
    const abR = validate(abBad);
    assert.ok(abR.errors.some((e) => /active_branch 'ghost-fork' points to no committed branch/.test(e)), 'B6a: dangling active_branch flagged: ' + abR.errors.join(' | '));
    // valid when the branch has a committed turn
    writeFileSync(join(abBad, 'TURNS', 'T0002.md'), '# T0002 @ghost-fork\n');
    writeFileSync(join(abBad, 'STATE.md'), 'save_revision: 2\nlast_turn: 0002\nactive_branch: ghost-fork\n');
    assert.ok(!validate(abBad).errors.some((e) => /points to no committed branch/.test(e)), 'B6a: known branch accepted');

    // --- B6b: a delta tagged with a different branch than its turn is contamination ---
    const cc = join(root, 'cross-branch');
    mkdirSync(join(cc, 'TURNS'), { recursive: true });
    writeFileSync(join(cc, 'TURNS', 'T0001.md'),
      '# T0001 @fork-1\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| set | world | a fact [T0001 @fork-2] |\n');
    writeFileSync(join(cc, 'STATE.md'), 'save_revision: 1\nlast_turn: 0001\n');
    assert.ok(validate(cc).errors.some((e) => /cross-branch contamination/.test(e)), 'B6b: cross-branch delta flagged');
    // same-branch delta is clean
    writeFileSync(join(cc, 'TURNS', 'T0001.md'),
      '# T0001 @fork-1\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| set | world | a fact [T0001 @fork-1] |\n');
    assert.ok(!validate(cc).errors.some((e) => /cross-branch contamination/.test(e)), 'B6b: same-branch delta clean');
  }

  // --- inventory + skill tree: new format clean, old format clean, bad values warned ---
  {
    const inv = join(root, 'inv');
    mkdirSync(join(inv, 'TURNS'), { recursive: true });
    writeFileSync(join(inv, 'TURNS', 'T0001.md'), '# T0001\n');
    const st = 'save_revision: 1\nlast_turn: 0001\nengine_version: 0.11\n';
    const good = '## Skills\n| skill | rating | desc |\n|---|---|---|\n| lore | 5 | reads old scripts |\n\n'
      + '## Equipment / resources\n| item | kind | slot | qty | note |\n|---|---|---|---|---|\n'
      + '| calipers | tool | main-hand | 1 | x |\n| watch | trinket | pack | 1 | y |\n\n'
      + '## Skill tree\n| node | name | branch | kind | tier | requires | cost_dp | status | desc | since |\n'
      + '|---|---|---|---|---|---|---|---|---|---|\n'
      + '| ab:resonance-sense@2 | Resonance II | Clockwork | ability | 2 | ab:resonance-sense | 8 | available | z | T0001 |\n';
    writeFileSync(join(inv, 'STATE.md'), st + 'equipped: main-hand=calipers; off-hand=; body=\n');
    writeFileSync(join(inv, 'CHARACTER.md'), good);
    let ir = validate(inv);
    assert.equal(ir.errors.length, 0, 'inv: ' + ir.errors.join(' | '));
    assert.ok(!ir.warnings.some((x) => /CHARACTER\.md|equipped/.test(x)), 'inv new format clean: ' + ir.warnings.join(' | '));
    writeFileSync(join(inv, 'CHARACTER.md'), '## Equipment / resources\n| item | note |\n|---|---|\n| letter | quest |\n');
    writeFileSync(join(inv, 'STATE.md'), st);
    assert.ok(!validate(inv).warnings.some((x) => x.includes('CHARACTER.md')), 'inv old format accepted');
    writeFileSync(join(inv, 'CHARACTER.md'), good.replace('| tool | main-hand', '| gadget | left-hand')
      .replace('| available |', '| bought |').replace('reads old scripts', 'x'.repeat(121)));
    writeFileSync(join(inv, 'STATE.md'), st + 'equipped: main-hand=sword\nequipped: body=\n');
    ir = validate(inv);
    const ws = ir.warnings.join(' | ');
    assert.ok(ws.includes('unknown kind/slot (e.g. calipers)') && ws.includes('bad id/status') && ws.includes('over 120'), ws);
    assert.ok(ws.includes('not in CHARACTER.md Equipment (e.g. sword)'), ws);
    assert.ok(ir.errors.some((e) => e.includes("'equipped' appears 2x")), ir.errors.join(' | '));
  }

  // --- B7: edge cases ---
  {
    // empty save (0 turns) passes validate with no warnings/errors
    const empty = join(root, 'empty');
    mkdirSync(join(empty, 'TURNS'), { recursive: true });
    writeFileSync(join(empty, 'STATE.md'), 'save_revision: 0\nlast_turn: 0\n');
    const er = validate(empty);
    assert.equal(er.errors.length, 0, 'B7: empty save no errors: ' + er.errors.join(' | '));
    assert.equal(er.warnings.length, 0, 'B7: empty save no warnings: ' + er.warnings.join(' | '));

    // >=50 loose turns triggers archive-report flag
    const ar50 = join(root, 'arc50');
    mkdirSync(join(ar50, 'TURNS'), { recursive: true });
    for (let n = 1; n <= 50; n++) writeFileSync(join(ar50, 'TURNS', `T${String(n).padStart(4, '0')}.md`), '#\n');
    const archMod = await import('../lib/archive.mjs');
    assert.equal(archMod.report(ar50).loose.shouldArchive, true, 'B7: 50 loose turns flags archive');

    // unknown KNOWLEDGE class defaults to gm-secret (boundary-deny) in the graph
    const kb = join(root, 'klass-boundary');
    mkdirSync(kb, { recursive: true });
    writeFileSync(join(kb, 'KNOWLEDGE.md'), '| owner | content | class | turn |\n|---|---|---|---|\n| npc:x | a secret | wut | T0001 |\n');
    writeFileSync(join(kb, 'STATE.md'), 'active_branch: main\n');
    assert.equal(buildGraph(kb).knows[0].class, 'gm-secret', 'B7: unknown class -> gm-secret (default-deny)');
    assert.equal(recall.classFilter([{ class: 'wut', holder: 'npc:x', branch: 'main' }]).length, 0, 'B7: unknown class dropped from packet');

    // RELATIONSHIPS with partial/missing axes handled (no throw, renders — for present axes)
    const relMod = await import('../lib/derive.mjs');
    const relLed = relMod.deriveLedgers({ 'relationship:npc:a->npc:b': [{ op: 'set', value: 'affection=0.4', turn: 'T0001' }] });
    assert.ok(/npc:a.*npc:b/s.test(relLed['RELATIONSHIPS.md']) && /—/.test(relLed['RELATIONSHIPS.md']), 'B7: partial relationship axes render with — placeholders');

    // deriveRows reciprocal-marriage op reciprocates
    const dr = relMod.deriveRows({ 'marriage:npc:a+npc:b': [{ op: 'set', value: '', turn: 'T0002' }] });
    assert.ok(dr.rel.some((e) => e.src === 'npc:a' && e.tgt === 'npc:b') && dr.rel.some((e) => e.src === 'npc:b' && e.tgt === 'npc:a'), 'B7: marriage reciprocates both directions');
  }

  // --- B9: missing-file paths surface in the packet (not a silent empty) ---
  {
    const mf = join(root, 'missing-files');
    mkdirSync(join(mf, 'TURNS'), { recursive: true });
    writeFileSync(join(mf, 'STATE.md'), 'active_branch: main\npresent: npc:bai\n');
    // no NPCS/KNOWLEDGE/THREADS/JOURNAL
    const mp2 = recall.assemble(mf);
    assert.ok(!mp2.sufficient && mp2.missing.includes('KNOWLEDGE.md') && mp2.missing.includes('THREADS.md'), 'B9: assemble names missing source files');
    const famMod = await import('../lib/famine.mjs');
    const fscan = famMod.famineScan(mf);
    assert.ok(!fscan.sufficient && fscan.missing.includes('THREADS.md'), 'B9: famineScan names missing source files');
  }

  // --- B1: rng CLI is deterministic and appends to DICE.md for replay ---
  {
    const { execFileSync } = await import('node:child_process');
    const cli = join(import.meta.dirname ?? new URL('.', import.meta.url).pathname, '..', 'cli.mjs');
    const rg = join(root, 'rng-game');
    mkdirSync(rg, { recursive: true });
    const run = (...args) => execFileSync(process.execPath, [cli, 'rng', rg, ...args], { encoding: 'utf8' });
    const p1 = run('pick', 'a,b,c,d,e', 'myseed');
    const p2 = run('pick', 'a,b,c,d,e', 'myseed');
    assert.equal(p1, p2, 'B1: rng pick reproducible from seed');
    const s1 = run('shuffle', 'a,b,c,d,e', 'myseed', '--json');
    const s2 = run('shuffle', 'a,b,c,d,e', 'myseed', '--json');
    assert.deepEqual(JSON.parse(s1).result, JSON.parse(s2).result, 'B1: rng shuffle reproducible');
    assert.equal(JSON.parse(s1).result.length, 5, 'B1: shuffle preserves all items');
    const dice = readFileSync(join(rg, 'DICE.md'), 'utf8');
    assert.ok(/rng pick/.test(dice) && /rng shuffle/.test(dice), 'B1: rng results appended to DICE.md for replay');
  }

  // --- Phase 0: api.mjs wraps the lib unchanged (structured-return tool surface) ---
  {
    // read-only tools equal their lib counterparts (shape-wrapped, no behavior change)
    assert.deepEqual(api.validate(clean), { ok: true, errors: [], warnings: validate(clean).warnings }, 'api.validate wraps validate');
    assert.deepEqual(api.project(proot), { ok: true, drift: [], derived: proj.compare(proot).derived }, 'api.project wraps compare');
    assert.deepEqual(api.graph(g), buildGraph(g), 'api.graph === buildGraph');
    assert.deepEqual(api.recall(rc).tiers, recall.assemble(rc).tiers, 'api.recall === assemble');
    assert.equal(api.preflight(clean).status, 'review-required', 'api.preflight passes through status');
    assert.equal(api.preflight(clean).ok, true, 'api.preflight.ok === structuralReady');
    assert.deepEqual(api.query(g, { holder: 'npc:bai', fact: 'red thread' }), { known: true }, 'api.query owned fact');
    assert.deepEqual(api.query(g, { holder: 'npc:nobody', fact: 'red thread' }), { known: false }, 'api.query non-holder');
    assert.throws(() => api.query(g, { holder: 'npc:bai' }), /need \{ holder, fact \}/, 'api.query validates args');
    const st = api.stat(clean);
    assert.ok(st.last_turn === 3 && st.state_last_turn === 3 && st.loose_turns === 3, 'api.stat computes save stats: ' + JSON.stringify(st));

    // mutating tools respect dry-run / write (same as lib)
    writeFileSync(join(proot, 'STATE.md'), 'last_turn: 0002\nsave_revision: sync-9\nworld_date: Year 812, Day 1\nposition: nursery\n'); // reintroduce drift
    const sdry = api.sync(proot, { write: false });
    assert.ok(!sdry.project.ok && sdry.reconcile.dryRun, 'api.sync dry-run reports drift, writes nothing');
    assert.ok(md.read(join(proot, 'STATE.md')).includes('sync-9'), 'api.sync dry-run did NOT modify STATE');
    const swrite = api.sync(proot, { write: true });
    assert.ok(swrite.reconcile.changed && proj.compare(proot).drift.length === 0, 'api.sync --write reconciles STATE');

    // api.rng is deterministic + appends to DICE.md, same as the CLI path
    const ar = join(root, 'api-rng');
    mkdirSync(ar, { recursive: true });
    const r1 = api.rng(ar, { op: 'pick', items: ['a', 'b', 'c', 'd', 'e'], seed: 'myseed' });
    const r2 = api.rng(ar, { op: 'pick', items: ['a', 'b', 'c', 'd', 'e'], seed: 'myseed' });
    assert.equal(r1.result, r2.result, 'api.rng deterministic from seed');
    assert.ok(/rng pick/.test(readFileSync(join(ar, 'DICE.md'), 'utf8')), 'api.rng appends to DICE.md');
    assert.throws(() => api.rng(ar, { op: 'roll', items: ['a'] }), /op must be pick\|shuffle/, 'api.rng rejects bad op');

    // TOOLS manifest: complete, typed, and the mutates flags match I2 (commit-barrier)
    const names = Object.keys(api.TOOLS).sort();
    assert.deepEqual(names, ['archive', 'export', 'famine', 'graph', 'haggle', 'loot', 'pack', 'power', 'preflight', 'price', 'project', 'query', 'recall', 'reconcile', 'replay', 'reward', 'rng', 'stat', 'sync', 'travel', 'unpack', 'validate'], 'TOOLS lists all 22 subcommands');
    for (const [n, t] of Object.entries(api.TOOLS)) {
      assert.equal(typeof t.handler, 'function', `TOOLS.${n} has a handler`);
      assert.ok(t.input_schema && t.input_schema.type === 'object' && t.input_schema.required.includes('gameDir'), `TOOLS.${n} has a JSON input_schema requiring gameDir`);
      assert.equal(typeof t.description, 'string', `TOOLS.${n} documented`);
    }
    const mutating = names.filter((n) => api.TOOLS[n].mutates).sort();
    assert.deepEqual(mutating, ['archive', 'reconcile', 'replay', 'rng', 'sync'], 'exactly the write-path tools carry mutates=true (I2 barrier)');
  }

  // --- Phase 1: otel.mjs — one trace, nine stage spans + tool span, state_commit_hash, tokens ---
  {
    const otel = await import('../otel.mjs');
    const { createHash } = await import('node:crypto');
    const og = join(root, 'otel-game');
    mkdirSync(join(og, 'TURNS'), { recursive: true });
    writeFileSync(join(og, 'STATE.md'), 'save_revision: 7\nlast_turn: 0007\n');

    // state_commit_hash equals the sha256 of the committed STATE.md bytes
    const expected = createHash('sha256').update(readFileSync(join(og, 'STATE.md'))).digest('hex');
    assert.equal(otel.stateCommitHash(og), expected, 'stateCommitHash === sha256(STATE.md)');
    writeFileSync(join(og, 'STATE.md'), 'save_revision: 8\nlast_turn: 0008\n');
    assert.notEqual(otel.stateCommitHash(og), expected, 'hash tracks STATE.md changes');
    const hash = otel.stateCommitHash(og);

    // a played turn → one trace with nine stage spans + a tool span (captured via injected sink)
    const STAGES = ['director', 'context', 'actor', 'resolution', 'narration', 'world-sim', 'story-fronts', 'memory', 'commit'];
    let captured = null;
    const turn = otel.startTurn('T0008', { skillVersion: 'test-1', sink: (p) => { captured = p; } });
    assert.equal(turn.enabled, true, 'injected sink enables tracing');
    for (const name of STAGES) {
      const out = await turn.stage(name, () => (name === 'director' ? turn.tool('validate', () => api.validate(og)) : name));
      if (name === 'director') assert.equal(out.ok, true, 'tool span returns the real engine result');
    }
    turn.usage({ inputTokens: 1200, outputTokens: 800 });
    const payload = await turn.end({ stateCommitHash: hash });
    assert.equal(payload, captured, 'end() hands the OTLP payload to the sink');

    const spans = captured.resourceSpans[0].scopeSpans[0].spans;
    const rootSpan = spans.find((s) => s.name === 'invoke_agent turn-loop');
    const stageSpans = spans.filter((s) => s.name.startsWith('stage '));
    const toolSpans = spans.filter((s) => s.name.startsWith('execute_tool '));
    assert.ok(rootSpan, 'one root invoke_agent span');
    assert.equal(stageSpans.length, 9, 'nine stage spans: ' + stageSpans.map((s) => s.name).join(','));
    assert.equal(toolSpans.length, 1, 'one execute_tool span');
    assert.ok(spans.every((s) => s === rootSpan || s.parentSpanId === rootSpan.spanId), 'every child parents to the root (one trace)');
    assert.ok(spans.every((s) => s.traceId === rootSpan.traceId && s.endTimeUnixNano), 'all spans share the trace id and are closed');

    const A = (s, k) => s.attributes.find((a) => a.key === k)?.value;
    assert.deepEqual(A(rootSpan, 'conversation.id'), { stringValue: 'T0008' }, 'turn_id is conversation.id');
    assert.deepEqual(A(rootSpan, 'state_commit_hash'), { stringValue: hash }, 'state_commit_hash attached to the trace');
    assert.deepEqual(A(rootSpan, 'skill_version'), { stringValue: 'test-1' }, 'skill_version attached');
    assert.deepEqual(A(rootSpan, 'gen_ai.usage.input_tokens'), { intValue: '1200' }, 'input tokens recorded');
    assert.deepEqual(A(rootSpan, 'gen_ai.usage.output_tokens'), { intValue: '800' }, 'output tokens recorded');
    assert.deepEqual(A(toolSpans[0], 'gen_ai.tool.name'), { stringValue: 'validate' }, 'tool span names the engine tool');
    const resAttr = captured.resourceSpans[0].resource.attributes.find((a) => a.key === 'service.version');
    assert.deepEqual(resAttr.value, { stringValue: 'test-1' }, 'resource carries skill version');

    // I3: with the exporter OFF (no env, no sink) the wrappers are a transparent pass-through
    assert.equal(otel.isEnabled(), false, 'disabled by default (RPG_OTEL unset in test env)');
    const off = otel.startTurn('T0009');
    assert.equal(off.enabled, false, 'no sink + no env → disabled handle');
    const passthrough = await off.stage('director', () => api.validate(og));
    assert.deepEqual(passthrough, api.validate(og), 'disabled stage returns the fn result unchanged (Tier-0 byte-identical)');
    assert.equal(await off.end({ stateCommitHash: hash }), null, 'disabled end() is a no-op');
  }

  // --- story export (spec: docs/features/story-export.md; twins in python/ and rust/) ---
  {
    const ex = await import('../lib/export.mjs');
    assert.equal(ex.inline('He said “hi” **now** *ok* & <b>'),
      'He said <span class="say">“hi”</span> <strong>now</strong> <em>ok</em> &amp; &lt;b&gt;', 'inline markup + dialogue');
    assert.equal(ex.inline('**open'), '<strong>open</strong>', 'unclosed tags are closed');
    assert.equal(ex.stripLead('T0160 — The Person', 'T'), 'The Person');
    const a = ex.renderTurn('# T0007 — Door\n\n| field | value |\n|---|---|\n| player_input | "come in" |\n\n## Scene\nShe waits.\nStill.\n\n> note\n\n- a\n- b\n\n## Committed deltas\n| x | y |\nhidden\n', 7);
    assert.ok(a.includes('<span class="tn">T0007</span>Door') && a.includes('› come in'), 'title + player line');
    assert.ok(a.includes('<p>She waits. Still.</p>') && a.includes('<blockquote><p>note</p></blockquote>') && a.includes('<ul><li>a</li><li>b</li></ul>'), 'blocks');
    assert.ok(!a.includes('hidden') && !a.includes('Scene'), 'bookkeeping sections dropped');
    assert.equal(ex.renderTurn('# T0001\n\n## Envelope\n| player_input | "x" |\n', 1), '', 'table-only turn skipped');
    const eg = join(root, 'export-game');
    mkdirSync(join(eg, 'TURNS', 'book-01'), { recursive: true });
    writeFileSync(join(eg, 'TURNS', 'book-01', '0001.md'), '# T0001 — One\n\nHello.\n');
    writeFileSync(join(eg, 'TURNS', '0051.md'), '# T0051 — Two\n\nAgain.\n');
    const out = api.exportBook(eg).path;
    const html = readFileSync(out, 'utf8');
    assert.ok(out.endsWith(join('exports', 'export-game.html')) && /Book 1<\/h2>[\s\S]*Book 2<\/h2>/.test(html), 'loose turns become the next book');
    assert.ok(!html.includes('id="learning"'), 'no LEARNING.md, no learning page');
    writeFileSync(join(eg, 'LEARNING.md'), '# LEARNING — Test\n\n## Chapter 1 — The Bridge\n- Problem: no boat\n');
    const lx = ex.render(eg);   // educational-genre.md: the classroom learning log is a page of the book
    assert.ok(lx.includes('<a href="#learning">Learning Log</a>') && lx.includes('<h4>Chapter 1 — The Bridge</h4>') && !lx.includes('T0000'), 'learning page');
  }

  // world packs (docs/features/world-packs.md): snapshot via preflight, pack, unpack, old-campaign gaps
  {
    const wp = await import('../lib/worldpack.mjs');
    const games = join(root, 'wp-games'), g = join(games, 'ash');
    mkdirSync(join(g, 'TURNS'), { recursive: true });
    writeFileSync(join(g, 'CAMPAIGN.md'), '# CAMPAIGN — Ash & Ember\n');
    writeFileSync(join(g, 'WORLD.md'), 'genesis\n');
    writeFileSync(join(g, 'CHARACTER.md'), 'hero A\n');
    writeFileSync(join(g, 'TURNS', '0000.md'), 'opening\n');
    assert.equal(wp.snapshotIfFresh(g), false, 'no snapshot mid-setup (no STATE.md yet)');
    writeFileSync(join(g, 'STATE.md'), '| last_turn | T0000 |\n| character_id | jian |\n| resources | 40 gold |\n| position | location=x |\n');   // P6 done
    assert.equal(wp.snapshotIfFresh(g), true, 'snapshot before T0001');
    writeFileSync(join(g, 'WORLD.md'), 'changed at T0001\n');
    writeFileSync(join(g, 'TURNS', '0001.md'), 't1\n');
    assert.equal(wp.snapshotIfFresh(g), false, 'never re-snapshot');
    const r = api.packWorld(g);
    assert.ok(r.ok && r.path.endsWith('ash.lbworld'));
    const doc = wp.read(r.path);
    assert.equal(doc.name, 'Ash & Ember');
    assert.deepEqual(Object.keys(doc.files), ['CAMPAIGN.md', 'FORMER_HERO.md', 'GHOST_STORY.md', 'STATE.md', 'WORLD.md']);
    assert.equal(doc.files['WORLD.md'], 'genesis\n');
    const b = api.unpackWorld(games, { pack: r.path }).gameDir;
    assert.ok(b.endsWith('ash-ember') && existsSync(join(b, 'PACK.md')));
    const st = readFileSync(join(b, 'STATE.md'), 'utf8');   // the former hero's kit stays behind (pack start)
    assert.ok(st.includes('| resources | none |') && st.includes('| character_id | unclaimed |') && !st.includes('jian'), st);
    assert.ok(st.includes('| position | location=x |') && !st.includes('hero_age'), st);
    assert.ok(readFileSync(join(b, 'PACK.md'), 'utf8').includes('never the former hero\'s'));
    assert.ok(api.unpackWorld(games, { pack: r.path }).gameDir.endsWith('ash-ember-2'), 'never overwrites');
    const o = join(games, 'old');
    mkdirSync(o);
    writeFileSync(join(o, 'CAMPAIGN.md'), '# CAMPAIGN — Old\n');
    writeFileSync(join(o, 'NPCS.md'), '| a | x [T0000] |\r\n| b | y [T0316] |\r\n');
    writeFileSync(join(o, 'KNOWLEDGE.md'), '| k0 | known [T0000] |\n| k | learned [T0042] |\n');
    const q = api.packWorld(o);
    assert.equal(q.ok, false); assert.equal(q.gaps, 2, '1 gap + 1 REVIEW'); assert.ok(q.request.includes('old/.genesis/'));
    assert.ok(!readFileSync(join(o, '.genesis', 'KNOWLEDGE.md'), 'utf8').includes('learned'), 'memory lines dropped');
    assert.throws(() => wp.build(o), /GENESIS-GAP/);
    const bad = Buffer.from(readFileSync(r.path)); bad[bad.length - 1] ^= 1;
    writeFileSync(join(games, 'bad.lbworld'), bad);
    assert.throws(() => wp.read(join(games, 'bad.lbworld')));
    writeFileSync(join(games, 'evil.lbworld'), wp.seal(Buffer.from(JSON.stringify({ files: { '../x.md': 'boom' }, format: 'lorebound-world-pack', name: 'x', version: 1 })), wp.packKey()));
    assert.throws(() => wp.read(join(games, 'evil.lbworld')), /bad file/);
  }

  console.log('selftest OK — md + validate + project(+reconcile) + prng + resolution + clocks + graph + recall + archive + rng/sync/stat + B1-B10 + api + otel + worldpack');
} finally {
  if (root) rmSync(root, { recursive: true, force: true });
}
