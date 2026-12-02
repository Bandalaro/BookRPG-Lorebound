// project.mjs — Bookkeeper. Parses turn envelopes and re-derives what the projection files
// SHOULD say from the committed op log, reports drift, and (gated) rewrites STATE.md.
// `replayAll` folds the FULL op log; it writes only the proven-safe STATE canon + a disposable
// derived-projection cache — it NEVER fabricates fiction-file ledgers (§7: flag, don't fill).
import { writeFileSync, copyFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import * as md from './md.mjs';
import { deriveLedgers, parseValWithError } from './derive.mjs';

// Parse one turn file into {num, env{}, close{}, deltas[], resolution{}}.
export function parseEnvelope(text, num) {
  const sections = {};
  let cur = null;
  for (const line of (text || '').split(/\r?\n/)) {
    const h = line.match(/^##\s+(.+?)\s*$/);
    if (h) { cur = h[1].toLowerCase(); sections[cur] = []; continue; }
    if (cur) sections[cur].push(line);
  }
  const textOf = (name) => (sections[name] || []).join('\n');
  const fieldsOf = (name) => Object.fromEntries(md.colonFields(textOf(name)));
  const deltas = md.parseTables(textOf('committed deltas')).map((d) => ({
    op: md.pick(d, ['op']) || '',
    target: md.pick(d, ['target']) || '',
    value: md.pick(d, ['value']) || '',
    turn: (d._row.match(md.TURN) || [])[0] || null,
  })).filter((d) => d.op || d.target);
  return { num, env: fieldsOf('envelope'), close: fieldsOf('close'), resolution: fieldsOf('resolution'), deltas };
}

// The latest canonical turn (highest number). Reads only that one file for the derive.
export function latestTurn(gameDir) {
  const turns = md.listTurnFiles(gameDir).filter((t) => t.num > 0 && !t.misnamed);
  if (!turns.length) return null;
  const top = turns.reduce((a, b) => (b.num > a.num ? b : a));
  const text = md.read(top.path);
  return text == null ? null : parseEnvelope(text, top.num);
}

// What STATE.md should say, derived from the committed turn log (authoritative).
export function derive(gameDir) {
  const turns = md.listTurnFiles(gameDir).filter((t) => t.num > 0 && !t.misnamed);
  const last = latestTurn(gameDir);
  const d = {
    last_turn: turns.length ? Math.max(...turns.map((t) => t.num)) : null,
    turn_file_count: turns.length,
  };
  if (last) {
    // save_revision is authoritative from the latest turn's Close block; else the turn number.
    d.save_revision = md.asInt(last.close.save_revision) ?? last.num;
    d.world_date = last.env.world_time_after || null;
    d.position = last.env.position || null;
  }
  return d;
}

// Compare derived (from turns) vs actual STATE.md. Read-only. Returns {drift:[{field,state,derived}]}.
export function compare(gameDir) {
  const d = derive(gameDir);
  const state = md.stateMap(gameDir);
  const drift = [];
  const cmp = (field, derived, { int = false } = {}) => {
    if (derived == null) return;
    const actual = state.get(field);
    const a = int ? md.asInt(actual) : (actual == null ? null : String(actual).trim());
    const e = int ? md.asInt(derived) : String(derived).trim();
    if (a !== e) drift.push({ field, state: actual ?? '(missing)', derived });
  };
  cmp('last_turn', d.last_turn, { int: true });
  cmp('save_revision', d.save_revision, { int: true });
  cmp('world_date', d.world_date);
  cmp('position', d.position);
  return { drift, derived: d };
}

// Bookkeeper write-half (BOUNDED): rewrite ONLY the drifted scalar fields in STATE.md.
// Dry-run by default. With {write:true}: backs up STATE.md -> STATE.md.bak first, then writes.
// Never touches turn files, never deletes, preserves every non-drifted line exactly.
export function reconcileState(gameDir, { write = false } = {}) {
  const path = join(gameDir, 'STATE.md');
  const orig = md.read(path);
  if (orig == null) return { ok: false, reason: 'no STATE.md', changes: [], dryRun: !write };
  const { drift } = compare(gameDir);
  let text = orig;
  const changes = [];
  for (const d of drift) {
    const { field, derived } = d;
    const re = new RegExp(`^(\\s*${field}\\s*:\\s*).*$`, 'mi');  // field names are known-safe identifiers
    if (re.test(text)) text = text.replace(re, (_m, p1) => p1 + derived);  // fn-form: derived may contain $
    else text = text.replace(/\s*$/, '') + `\n${field}: ${derived}\n`;     // append if missing
    changes.push({ field, from: d.state, to: derived });
  }
  const changed = text !== orig;
  const result = { ok: true, changed, changes, dryRun: !write };
  if (write && changed) {
    copyFileSync(path, path + '.bak');   // backup-first (safety protocol)
    writeFileSync(path, text);
    result.backup = path + '.bak';
  }
  return result;
}

// --- Phase 22 (BOOK-01): the full-op-log replay engine. ---
// foldLog is PURE: it reduces every committed delta across the whole turn log into a deterministic
// projection, keyed by target, preserving order + provenance. `add` ops accumulate (append ledger);
// `set`/`advance` ops are latest-wins scalars. Schema-agnostic over thread:/knowledge:/relationship:/world.
export function foldLog(log = []) {
  const byTarget = {};
  const ops = [];
  for (const t of log) {
    const tid = `T${String(t.num).padStart(4, '0')}`;
    for (const d of t.deltas) {
      if (!d.target) continue;
      const rec = { op: d.op, value: d.value, turn: d.turn || tid };
      ops.push({ target: d.target, ...rec });
      (byTarget[d.target] ||= []).push(rec);
    }
  }
  return { ops, byTarget };
}

// replayAll (GATED, §7 SAFETY PROTOCOL): rebuild the projection from the full op log.
// Dry-run by default. With {write:true} it rewrites ONLY the proven-safe STATE canon (via
// reconcileState — backup-first) and a DISPOSABLE derived-projection cache (`.cache/replay.json`,
// rebuildable, never canon). It NEVER writes/fabricates fiction-file ledgers (KNOWLEDGE/RELATIONSHIPS/
// WORLD/fronts) — those are flagged as derivedLedgers for follow-on plans, never invented (§7 rule 4).
// Never touches or deletes a turn file. Idempotent: on a clean log the STATE write is a no-op.
export function replayAll(gameDir, { write = false } = {}) {
  const turns = md.listTurnFiles(gameDir).filter((t) => t.num > 0 && !t.misnamed).sort((a, b) => a.num - b.num);
  const log = [];
  for (const t of turns) { const text = md.read(t.path); if (text != null) log.push(parseEnvelope(text, t.num)); }
  const fold = foldLog(log);

  // B5: surface malformed delta values (e.g. `affection:0.5`) instead of silently dropping them.
  // Collected across the whole fold so a bad op naming its turn can be reported; a non-empty list
  // must block the write-half (cli refuses --write; dry-run still allowed).
  const derivationErrors = [];
  for (const [target, recs] of Object.entries(fold.byTarget)) {
    for (const r of recs) {
      const { errors } = parseValWithError(r.value);
      for (const e of errors) derivationErrors.push({ turn: r.turn, target, part: e });
    }
  }
  if (derivationErrors.length && write) {
    return { ok: false, dryRun: false, turns: turns.length, ops: fold.ops.length, derivationErrors,
      reason: 'malformed delta op(s) — refusing to write' };
  }

  const state = derive(gameDir);
  const stateResult = reconcileState(gameDir, { write });   // STATE canon — proven, backup-first

  // BOOK-02…08: render every fiction-file ledger the op log specifies (derive.mjs). Backup-first,
  // idempotent (same ops → identical text → no rewrite), and ledgers absent from the op log are never
  // touched (§7 flag-don't-fill). The model commits structured deltas; the engine owns the grid.
  const ledgerText = deriveLedgers(fold.byTarget);
  const ledgers = [];
  for (const [name, text] of Object.entries(ledgerText)) {
    const path = join(gameDir, name);
    const existing = md.read(path);
    const changed = existing !== text;
    ledgers.push({ file: name, changed });
    if (write && changed) {
      if (existing != null) copyFileSync(path, path + '.bak');   // backup-first
      writeFileSync(path, text);
    }
  }

  let cache = null;
  if (write) {
    mkdirSync(join(gameDir, '.cache'), { recursive: true });
    cache = join(gameDir, '.cache', 'replay.json');
    writeFileSync(cache, JSON.stringify({ generatedFrom: 'turn-log', turns: turns.length, state, byTarget: fold.byTarget }, null, 2));
  }
  return { ok: true, dryRun: !write, turns: turns.length, ops: fold.ops.length, state: stateResult, ledgers, cache, derivedLedgers: fold.byTarget, derivationErrors };
}
