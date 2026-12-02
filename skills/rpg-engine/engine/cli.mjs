#!/usr/bin/env node
// cli.mjs — single entry for the RPG-Engine Node tools. Pure stdlib.
// Usage: node engine/cli.mjs <command> <game_dir> [--json]
// Commands (wired as modules land): validate, project [more: graph, query, recall, tick ...]
//
// CODE-01: this output is a DEV/OOC surface. The GM must NEVER relay it into player-facing
// narration (no paths, exit codes, or raw numbers in prose). It feeds the Director/Verifier only.
import { validate } from './lib/validate.mjs';
import { compare, reconcileState, replayAll } from './lib/project.mjs';
import { buildGraph, query } from './lib/graph.mjs';
import { report as archiveReport, archiveBook } from './lib/archive.mjs';
import { assemble } from './lib/recall.mjs';
import { famineScan } from './lib/famine.mjs';
import { preflight } from './lib/preflight.mjs';
import * as api from './api.mjs';

const [, , cmd, gameDir, ...rest] = process.argv;
const asJson = rest.includes('--json');

function fail(msg) { process.stderr.write(msg + '\n'); process.exit(2); }

if (!cmd) fail('usage: rpg <command> <game_dir> [--json]   (commands: validate)');

switch (cmd) {
  case 'preflight': {
    if (!gameDir) fail('preflight: missing <game_dir>');
    const r = preflight(gameDir);
    if (asJson) process.stdout.write(JSON.stringify(r, null, 2) + '\n');
    else {
      process.stdout.write(`PREFLIGHT ${r.status}\n`);
      for (const e of r.structural.errors) process.stdout.write(`FAIL ${e}\n`);
      for (const d of r.projection.drift) process.stdout.write(`DRIFT ${d.field}\n`);
      for (const item of r.requiredReview) process.stdout.write(`REVIEW ${item.signal || item.reason || item.kind}: ${item.action}\n`);
    }
    // 0 = structural checks passed; never a certificate of prose/payoff quality.
    process.exit(r.structuralReady ? 0 : 1);
  }
  case 'validate': {
    if (!gameDir) fail('validate: missing <game_dir>');
    const { errors, warnings } = validate(gameDir);
    if (asJson) {
      process.stdout.write(JSON.stringify({ ok: errors.length === 0, errors, warnings }, null, 2) + '\n');
    } else {
      for (const w of warnings) process.stdout.write(`WARN  ${w}\n`);
      for (const e of errors) process.stdout.write(`FAIL  ${e}\n`);
      process.stdout.write(errors.length
        ? `\n${errors.length} error(s), ${warnings.length} warning(s)\n`
        : `OK  (${warnings.length} warning(s))\n`);
    }
    process.exit(errors.length ? 1 : 0);
  }
  case 'project': {
    if (!gameDir) fail('project: missing <game_dir>');
    const { drift, derived } = compare(gameDir);
    if (asJson) {
      process.stdout.write(JSON.stringify({ ok: drift.length === 0, drift, derived }, null, 2) + '\n');
    } else {
      for (const x of drift) process.stdout.write(`DRIFT ${x.field}: STATE='${x.state}' but turn-log derives '${x.derived}'\n`);
      process.stdout.write(drift.length ? `\n${drift.length} drift(s) — reconcile via rpg-sync\n` : 'OK  STATE matches the turn log\n');
    }
    process.exit(drift.length ? 1 : 0);
  }
  case 'reconcile': {
    if (!gameDir) fail('reconcile: missing <game_dir>');
    const write = rest.includes('--write');
    const r = reconcileState(gameDir, { write });
    if (!r.ok) fail(`reconcile: ${r.reason}`);
    if (asJson) { process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(0); }
    if (!r.changed) { process.stdout.write('OK  STATE already matches the turn log — nothing to reconcile\n'); process.exit(0); }
    for (const c of r.changes) process.stdout.write(`${write ? 'SET  ' : 'WOULD SET '}${c.field}: '${c.from}' -> '${c.to}'\n`);
    process.stdout.write(write ? `\nWrote STATE.md (backup: ${r.backup})\n` : `\nDRY-RUN — ${r.changes.length} field(s); re-run with --write to apply\n`);
    process.exit(0);
  }
  case 'replay': {
    if (!gameDir) fail('replay: missing <game_dir>');
    const write = rest.includes('--write');
    const r = replayAll(gameDir, { write });
    if (asJson) { process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(r.ok === false ? 1 : 0); }
    if (r.derivationErrors && r.derivationErrors.length) {
      for (const d of r.derivationErrors) process.stdout.write(`MALFORMED ${d.turn} ${d.target}: '${d.part}' (expected key=value)\n`);
      if (r.ok === false) { process.stdout.write(`\n${r.derivationErrors.length} malformed op(s) — refusing to write; fix the turn(s) above\n`); process.exit(1); }
      process.stdout.write(`\n${r.derivationErrors.length} malformed op(s) — dry-run only; --write is blocked until fixed\n`);
    }
    process.stdout.write(`replayed ${r.ops} op(s) across ${r.turns} turn(s); targets: ${Object.keys(r.derivedLedgers || {}).length}\n`);
    if (r.state.changed) for (const c of r.state.changes) process.stdout.write(`${write ? 'SET  ' : 'WOULD SET '}${c.field}: '${c.from}' -> '${c.to}'\n`);
    else process.stdout.write('STATE already matches the op log (idempotent)\n');
    process.stdout.write(write ? `wrote STATE${r.state.backup ? ` (backup: ${r.state.backup})` : ''} + cache ${r.cache}\n` : `\nDRY-RUN — re-run with --write to apply (STATE + .cache only; fiction ledgers never fabricated)\n`);
    process.exit(0);
  }
  case 'archive': {
    if (!gameDir) fail('archive: missing <game_dir>');
    const write = rest.includes('--write');
    if (write || rest.includes('--archive-book')) {
      // WRITE-HALF: copy->verify->delete the oldest completed book block (backs up TURNS/ first).
      const m = archiveBook(gameDir, { write });
      if (asJson) { process.stdout.write(JSON.stringify(m, null, 2) + '\n'); process.exit(m.ok ? 0 : 1); }
      if (!m.ok) fail(`archive --write: ${m.reason}`);
      if (!m.changed) { process.stdout.write(`OK  nothing to archive (${m.reason})\n`); process.exit(0); }
      process.stdout.write(`${write ? 'MOVED' : 'WOULD MOVE'} ${m.moved.length} turn(s) into book-${String(m.book).padStart(2, '0')}/ (T${String(m.moved[0]).padStart(4, '0')}..T${String(m.moved[m.moved.length - 1]).padStart(4, '0')})\n`);
      process.stdout.write(write ? `backup: ${m.backup}\n` : `\nDRY-RUN — re-run with --write to apply\n`);
      process.exit(0);
    }
    const r = archiveReport(gameDir);
    if (asJson) { process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(0); }
    process.stdout.write(`loose turns in TURNS/: ${r.loose.count}${r.loose.shouldArchive ? ' (>=50 — archive the oldest block)' : ''}\n`);
    for (const g of r.bookGaps) process.stdout.write(`missing Book summary: book-${g.book} (${g.turns})\n`);
    for (const b of r.bloat) process.stdout.write(`bloat (GC candidate): ${b.file} — ${b.kb} KB\n`);
    if (!r.bookGaps.length && !r.bloat.length && !r.loose.shouldArchive) process.stdout.write('OK  nothing to archive or clean\n');
    process.exit(0);
  }
  case 'recall': {
    if (!gameDir) fail('recall: missing <game_dir>');
    // Always a DEV/OOC packet (CODE-01) — the Director reads this, never the player.
    const packet = assemble(gameDir);
    if (!asJson && packet.missing && packet.missing.length) process.stderr.write(`RECALL (incomplete data) — missing ${packet.missing.join(', ')}\n`);
    process.stdout.write(JSON.stringify(packet, null, 2) + '\n');
    process.exit(0);
  }
  case 'famine': {
    if (!gameDir) fail('famine: missing <game_dir>');
    // CODE-01 OOC Director signal: which lazy-default alarms are overdue on this save (read-only).
    const r = famineScan(gameDir);
    if (asJson) { process.stdout.write(JSON.stringify(r, null, 2) + '\n'); process.exit(0); }
    const incomplete = r.sufficient ? '' : ' (manual review required)';
    process.stdout.write(r.fired.length ? `FAMINE${incomplete}  ${r.fired.join(', ')}\n` : `REVIEW${incomplete}  no detected signal; narrative quality not certified\n`);
    for (const i of r.insufficient) process.stdout.write(`(insufficient data) ${i}\n`);
    process.exit(0);
  }
  case 'graph': {
    if (!gameDir) fail('graph: missing <game_dir>');
    process.stdout.write(JSON.stringify(buildGraph(gameDir), null, 2) + '\n'); // DEV artifact — never shown to a player (CODE-01)
    process.exit(0);
  }
  case 'query': {
    if (!gameDir) fail('query: missing <game_dir>');
    const h = argVal(rest, '--holder'), f = argVal(rest, '--fact');
    if (!h || !f) fail('query: need --holder <id> --fact "<claim>"');
    const known = query(gameDir, h, f);
    process.stdout.write((known ? 'KNOWN' : 'NOT-KNOWN') + '\n');
    process.exit(known ? 0 : 1);
  }
  case 'rng': {
    // B1: deterministic RNG CLI. `rng <game_dir> <op> <args...> [seed]`.
    // Delegates to api.rng (one implementation; result appended to DICE.md for replay).
    if (!gameDir) fail('rng: missing <game_dir>');
    const op = rest[0];
    if (!op || !['pick', 'shuffle'].includes(op)) fail('rng: op must be pick|shuffle — rng <dir> pick a,b,c [seed]');
    const items = (rest[1] || '').split(',').map((s) => s.trim()).filter(Boolean);
    if (!items.length) fail('rng: need a comma-separated list — rng <dir> pick a,b,c [seed]');
    const { seed, result } = api.rng(gameDir, { op, items, seed: rest[2] });
    if (asJson) { process.stdout.write(JSON.stringify({ op, seed, result }, null, 2) + '\n'); process.exit(0); }
    process.stdout.write(`${op}: ${Array.isArray(result) ? result.join(', ') : result}\n`);
    process.exit(0);
  }
  case 'sync': {
    // B8: validate -> project -> reconcile, reporting each stage. Called by companion skills.
    if (!gameDir) fail('sync: missing <game_dir>');
    const write = rest.includes('--write');
    const out = api.sync(gameDir, { write });
    const { validate: v, project: p, reconcile: rec } = out;
    if (asJson) { process.stdout.write(JSON.stringify({ validate: v, project: p, reconcile: rec }, null, 2) + '\n'); process.exit(out.ok ? 0 : 1); }
    process.stdout.write(`[validate] ${v.ok ? 'OK' : `${v.errors.length} error(s)`} (${v.warnings.length} warning(s))\n`);
    for (const e of v.errors) process.stdout.write(`  FAIL ${e}\n`);
    process.stdout.write(`[project]  ${p.ok ? 'OK — STATE matches turn log' : `${p.drift.length} drift(s)`}\n`);
    process.stdout.write(`[reconcile] ${rec.changed ? `${write ? 'wrote' : 'would write'} ${rec.changes.length} field(s)` : 'nothing to reconcile'}\n`);
    process.exit(out.ok ? 0 : 1);
  }
  case 'stat': {
    // B8: compact save stats as JSON for companion skills.
    if (!gameDir) fail('stat: missing <game_dir>');
    process.stdout.write(JSON.stringify(api.stat(gameDir), null, 2) + '\n');
    process.exit(0);
  }
  case 'export': {
    // Story book: one self-contained HTML file in <games root>/exports/.
    if (!gameDir) fail('export: missing <game_dir>');
    process.stdout.write(api.exportBook(gameDir).path + '\n');
    process.exit(0);
  }
  case 'pack': {
    // World pack: <games root>/packs/<slug>.lbworld, or the GM gap request for an old campaign.
    if (!gameDir) fail('pack: missing <game_dir>');
    const r = api.packWorld(gameDir);
    process.stdout.write((r.ok ? r.path : `${r.gaps} gap(s) to fill first:\n${r.request}`) + '\n');
    process.exit(r.ok ? 0 : 2);
  }
  case 'unpack': {
    // unpack <pack.lbworld> <games_root>
    const [pack, root] = [gameDir, rest.find((a) => !a.startsWith('--'))];
    if (!pack || !root) fail('unpack: usage: unpack <pack.lbworld> <games_root>');
    process.stdout.write(api.unpackWorld(root, { pack }).gameDir + '\n');
    process.exit(0);
  }
  case 'price': case 'reward': case 'loot': case 'travel': case 'haggle': case 'power': {
    // Lite helpers: rpg <helper> - '<json args>'  (pure; the dir argument is ignored)
    let args = {};
    try { args = JSON.parse(rest.find((a) => a.startsWith('{')) || '{}'); } catch { fail(`${cmd}: args must be one JSON object`); }
    process.stdout.write(JSON.stringify(api.TOOLS[cmd].handler(gameDir, args), null, 2) + '\n');
    process.exit(0);
  }
  default:
    fail(`unknown command '${cmd}' (have: validate, project, reconcile, replay, archive, recall, famine, graph, query, rng, sync, stat, export, pack, unpack, price, reward, loot, travel, haggle, power)`);
}

function argVal(args, flag) {
  const i = args.indexOf(flag);
  return i >= 0 && i + 1 < args.length ? args[i + 1] : null;
}
