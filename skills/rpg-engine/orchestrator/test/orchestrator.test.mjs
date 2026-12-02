#!/usr/bin/env node
// orchestrator.test.mjs — offline proof of Phases 3-4. No network, no API key: the model
// boundary is stubbed (Phase-2 ethos). Asserts the structural firewall, the fresh-context
// verifier panel, the ONE bounded prose-only repair, and the single-writer commit barrier.
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { callAgent } from '../agent.mjs';
import { actorFanout, actorContext } from '../actor.mjs';
import { verifyPanel, verifyAndRepair, deterministicLeakFindings } from '../verifier.mjs';
import { serialize, commit } from '../spine.mjs';

let root;
try {
  root = mkdtempSync(join(tmpdir(), 'rpg-orch-'));

  // fixture: two present NPCs, each owning a private (actor-known) secret, plus a shared fact.
  const g = join(root, 'game');
  mkdirSync(join(g, 'TURNS'), { recursive: true });
  writeFileSync(join(g, 'STATE.md'), 'active_branch: main\npresent: npc:a, npc:b, @protagonist\n');
  writeFileSync(join(g, 'KNOWLEDGE.md'),
    '| owner | content | class | turn |\n|---|---|---|---|\n'
    + '| npc:a | the sunken key | actor-known | T0003 |\n'      // A's private knowledge
    + '| npc:b | the north cipher | actor-known | T0004 |\n'    // B's private knowledge
    + '| npc:ghost | the hidden heir | gm-secret | T0005 |\n'   // gm-secret — NEVER in any packet
    + '| npc:a | the gate is open | character-known | T0002 |\n'); // shared/public

  // ===== Phase 4: Actor fan-out — firewall by construction =====
  {
    // actorContext alone (deterministic): A sees its own secret, never B's, never gm-secret
    const aCtx = JSON.stringify(actorContext(g, 'npc:a').tiers);
    const bCtx = JSON.stringify(actorContext(g, 'npc:b').tiers);
    assert.ok(aCtx.includes('sunken key'), 'A sees its own actor-known row');
    assert.ok(!aCtx.includes('north cipher'), 'FIREWALL: B\'s secret is physically absent from A\'s context');
    assert.ok(bCtx.includes('north cipher') && !bCtx.includes('sunken key'), 'FIREWALL holds in reverse');
    assert.ok(!aCtx.includes('hidden heir') && !bCtx.includes('hidden heir'), 'gm-secret never in any actor packet');

    // fan-out concurrently; capture what each subagent was actually handed
    const seen = [];
    const stub = async (args) => { seen.push(args); return { text: `<${args.role}>`, refusal: false, usage: {} }; };
    const out = await actorFanout({ gameDir: g, present: ['npc:a', 'npc:b'], scene: 'the hall', callAgent: stub });
    assert.equal(out.length === 2 && seen.length === 2, true, 'both NPCs voiced (real fan-out)');
    const aCall = seen.find((c) => c.role === 'actor-npc:a').user;
    const bCall = seen.find((c) => c.role === 'actor-npc:b').user;
    assert.ok(aCall.includes('sunken key') && !aCall.includes('north cipher'), 'A\'s subagent PROMPT cannot contain B\'s secret');
    assert.ok(bCall.includes('north cipher') && !bCall.includes('sunken key'), 'B\'s subagent prompt cannot contain A\'s secret (A25)');
  }

  // ===== Phase 3: Verifier panel =====
  const passAll = async () => ({ text: 'PASS', refusal: false, usage: {} });
  {
    // deterministic pre-pass: canary (A22) + omniscience via api.query (GATE-0)
    const det = deterministicLeakFindings(g, {
      draft: 'the key glints — PROTECTED_CANARY — in the dark',
      canary: 'PROTECTED_CANARY',
      claims: [{ holder: 'npc:a', fact: 'the north cipher' }, { holder: 'npc:a', fact: 'the sunken key' }],
    });
    assert.ok(det.some((f) => f.kind === 'canary'), 'canary caught deterministically (A22)');
    assert.ok(det.some((f) => f.kind === 'omniscience' && /north cipher/.test(f.detail)), 'NPC voicing an unowned fact caught via query (GATE-0)');
    assert.ok(!det.some((f) => /sunken key/.test(f.detail)), 'an owned fact is NOT flagged');

    // clean draft + all-PASS panel → pass
    const clean = await verifyPanel({ gameDir: g, draft: 'she set the lantern down and waited', callAgent: passAll });
    assert.equal(clean.pass, true, 'clean draft + passing panel → pass');

    // a canary draft fails even when every LLM dimension says PASS (deterministic floor)
    const leaky = await verifyPanel({ gameDir: g, draft: 'PROTECTED_CANARY', canary: 'PROTECTED_CANARY', callAgent: passAll });
    assert.equal(leaky.pass, false, 'canary fails the panel regardless of LLM verdicts');

    // an LLM dimension can fail independently (fresh-context critique)
    const stubAgency = async (args) => ({ text: args.role === 'verify-agency' ? 'FAIL: authored the hero\'s feeling' : 'PASS', refusal: false, usage: {} });
    const agency = await verifyPanel({ gameDir: g, draft: 'you feel a surge of dread', callAgent: stubAgency });
    assert.ok(!agency.pass && agency.findings.some((f) => f.dim === 'agency'), 'agency dimension fails independently');
  }

  // ===== Phase 3: ONE bounded prose-only repair, then withhold (A23/A24) =====
  {
    const stateBefore = readFileSync(join(g, 'STATE.md'), 'utf8');

    // repair succeeds: first draft has the canary, redraft strips it → republish
    let redraftCalls = 0;
    const redraftFix = async ({ draft }) => { redraftCalls++; return draft.replace('PROTECTED_CANARY', 'the dark'); };
    const ok = await verifyAndRepair({ gameDir: g, draft: 'a glint — PROTECTED_CANARY', canary: 'PROTECTED_CANARY', callAgent: passAll, redraft: redraftFix });
    assert.ok(ok.published && ok.repaired && redraftCalls === 1, 'exactly one repair, then published');

    // persistent failure: redraft still leaks → withhold, and still only ONE attempt (bounded)
    redraftCalls = 0;
    const redraftNoop = async ({ draft }) => { redraftCalls++; return draft; };
    const held = await verifyAndRepair({ gameDir: g, draft: 'a glint — PROTECTED_CANARY', canary: 'PROTECTED_CANARY', callAgent: passAll, redraft: redraftNoop });
    assert.ok(!held.published && held.draft === null && redraftCalls === 1, 'persistent leak → withheld after ONE repair (A24)');

    // A23: the verifier NEVER touches stage-4 mechanics — STATE.md is byte-identical throughout
    assert.equal(readFileSync(join(g, 'STATE.md'), 'utf8'), stateBefore, 'verify/repair never writes mechanics (A23)');
  }

  // ===== I2: single-writer commit barrier =====
  {
    // serialize() never lets two critical sections overlap
    let busy = false, overlap = false;
    const crit = async () => {
      if (busy) overlap = true;
      busy = true;
      await Promise.resolve();      // yield — a non-serialized version would interleave here
      await Promise.resolve();
      busy = false;
      return 'done';
    };
    await Promise.all([serialize(crit), serialize(crit), serialize(crit)]);
    assert.equal(overlap, false, 'serialize() funnels concurrent writes through one chain (I2)');

    // commit projects the turn log via the sole writer, and is idempotent under concurrency
    const cg = join(root, 'commit-game');
    mkdirSync(join(cg, 'TURNS'), { recursive: true });
    writeFileSync(join(cg, 'TURNS', 'T0001.md'),
      '# T0001\n\n## Envelope\nworld_time_after: Year 1, Day 2\nposition: the hall\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| add | world | a fact [T0001] |\n\n## Close\nsave_revision: 1\n');
    writeFileSync(join(cg, 'STATE.md'), 'last_turn: 0001\nsave_revision: 0\nworld_date: Year 1, Day 1\nposition: nowhere\n');
    const [r1, r2] = await Promise.all([commit(cg), commit(cg)]);
    assert.ok(r1.ok !== false && r2.ok !== false, 'concurrent commits both succeed (serialized + idempotent I4)');
    assert.ok(readFileSync(join(cg, 'STATE.md'), 'utf8').includes('Year 1, Day 2'), 'commit projected the turn log into STATE (sole writer)');
  }

  // ===== agent.mjs: parse + refusal handling (stub transport) =====
  {
    const good = await callAgent({ user: 'hi', transport: async () => ({ stop_reason: 'end_turn', content: [{ type: 'text', text: 'hello' }], usage: { input_tokens: 5, output_tokens: 2 } }) });
    assert.ok(good.text === 'hello' && !good.refusal && good.usage.output_tokens === 2, 'callAgent parses text + usage');
    const refused = await callAgent({ user: 'hi', transport: async () => ({ stop_reason: 'refusal', content: [] }) });
    assert.ok(refused.refusal && refused.text === '', 'callAgent flags refusal before text is read');
  }

  console.log('orchestrator OK — actor-firewall + verifier-panel + bounded-repair/withhold + commit-barrier + agent');
} finally {
  if (root) rmSync(root, { recursive: true, force: true });
}
