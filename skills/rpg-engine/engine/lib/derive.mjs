// derive.mjs — Phase 22 BOOK-02…08: render the fiction-file ledgers from the committed op log.
// Pure, no I/O. The MODEL commits structured deltas; the ENGINE renders the grid — "model names the
// fact, code files the grid." Deterministic + idempotent: same ops → byte-identical ledger text.
//
// COMMITTED-DELTA CONTRACT (the `value` column is `key=value; key=value`, optional `[Tnnnn]` provenance):
//   knowledge:<owner>        content=<text>; class=<player-visible|character-known|actor-known|gm-secret>
//   relationship:<a>-><b>    affection=..; trust=..; respect=..; fear=..; rivalry=..; obligation=..  (latest-wins per edge)
//   marriage:<a>+<b>         (no value needed) -> reciprocal married edges on BOTH directions (BOOK-06)
//   thread:<id>              status=<open|resolved|retired>; hook=<text>                 (latest-wins per id)
//   world                    subject=<s>; fact=<text>; class=<c>                         (append + supersede by subject, BOOK-07)
//   journal                  event=<text>; impact=<0-10>; reps=<n>                       (append; salience computed, BOOK-05)
//   scene:<id>               status=..; local_day=..; position=..                        (latest-wins per id, BOOK-08)
//   front:<id>               tag=..; stage=..; clock=..; max=..; last_moved=..           (latest-wins per id, BOOK-02)
import { salience } from './recall.mjs';

const AXES = ['affection', 'trust', 'respect', 'fear', 'rivalry', 'obligation'];
const clean = (s) => String(s ?? '').replace(/\s*\[T\d+\]\s*$/i, '').trim();   // strip provenance tail
function parseVal(s = '') {
  return parseValWithError(s).fields;
}

// Like parseVal but surfaces malformed ops instead of silently dropping them.
// A part that LOOKS like a field (has non-whitespace, isn't bare prose) but fails the
// `key=value` shape (e.g. `affection:0.5`) is an error, not a skip. A bare value with no
// `=` and no `:` is treated as free-text (legit: `content=...` shorthand), so only
// colon-or-malformed-separator parts flag. Returns {ok, fields, errors:[string]}.
export function parseValWithError(s = '') {
  const o = {};
  const errors = [];
  for (const part of clean(s).split(';')) {
    const p = part.trim();
    if (!p) continue;
    const m = p.match(/^([a-z_]+)\s*=\s*(.+?)$/i);
    if (m) { o[m[1].toLowerCase()] = m[2].trim(); continue; }
    // malformed: a key-ish token followed by a non-`=` separator (`:`, `==`, etc.)
    if (/^[a-z_]+\s*[:=]/i.test(p)) errors.push(p);
  }
  return { ok: errors.length === 0, fields: o, errors };
}
const table = (header, rows) => [`| ${header.join(' | ')} |`, `|${header.map(() => '---').join('|')}|`, ...rows].join('\n') + '\n';
const cell = (v) => (v == null || v === '' ? '—' : String(v));

// Fold the op log's byTarget map into canonical ledger ROW models (pure, no rendering yet).
export function deriveRows(byTarget = {}) {
  const know = [], rel = [], thread = [], world = [], journal = [], scene = [], front = [];
  const worldBySubject = new Map();
  for (const [target, recs] of Object.entries(byTarget)) {
    const last = recs[recs.length - 1];
    if (target.startsWith('knowledge:')) {
      const owner = target.slice(10);
      const byContent = new Map();
      for (const r of recs) { const v = parseVal(r.value); const content = v.content || clean(r.value);
        byContent.set(content, { owner, content, class: v.class || 'character-known', turn: r.turn }); }
      for (const row of byContent.values()) know.push(row);
    } else if (target.startsWith('relationship:')) {
      const [src, tgt] = target.slice(13).split('->');
      const axes = {}; for (const r of recs) Object.assign(axes, parseVal(r.value));
      rel.push({ src, tgt, axes, turn: last.turn });
    } else if (target.startsWith('marriage:')) {
      const [a, b] = target.slice(9).split('+');
      rel.push({ src: a, tgt: b, axes: { obligation: '1.0', married: 'true' }, turn: last.turn });   // BOOK-06 reciprocal
      rel.push({ src: b, tgt: a, axes: { obligation: '1.0', married: 'true' }, turn: last.turn });
    } else if (target.startsWith('thread:')) {
      const v = parseVal(last.value);
      thread.push({ id: target.slice(7), status: v.status || 'open', hook: v.hook || clean(last.value), turn: last.turn });
    } else if (target === 'world') {
      for (const r of recs) { const v = parseVal(r.value); const subj = v.subject || 'world';
        if (worldBySubject.has(subj)) worldBySubject.get(subj).valid_to = r.turn;                    // BOOK-07 supersede
        const row = { subject: subj, fact: v.fact || clean(r.value), class: v.class || 'player-visible', valid_from: r.turn, valid_to: '' };
        world.push(row); worldBySubject.set(subj, row); }
    } else if (target === 'journal') {
      for (const r of recs) { const v = parseVal(r.value);
        journal.push({ event: v.event || clean(r.value), turn: r.turn, salience: salience({ impact: +v.impact || 0, reps: +v.reps || 0 }).toFixed(2) }); }
    } else if (target.startsWith('scene:')) {
      const v = parseVal(last.value);
      scene.push({ scene: target.slice(6), status: v.status || 'active', local_day: v.local_day || '', position: v.position || '', turn: last.turn });
    } else if (target.startsWith('front:')) {
      const v = parseVal(last.value);
      front.push({ id: target.slice(6), tag: v.tag || '', stage: v.stage || '', clock: v.clock || '', max: v.max || '', last_moved: v.last_moved || last.turn });
    }
  }
  return { know, rel, thread, world, journal, scene, front };
}

// Render each ledger to canonical .md text. Only files with >=1 derived row are returned (never
// clobber a ledger the op log says nothing about — §7 flag-don't-fill applies to whole files too).
export function deriveLedgers(byTarget = {}) {
  const r = deriveRows(byTarget);
  const out = {};
  if (r.know.length) out['KNOWLEDGE.md'] = table(['owner', 'content', 'class', 'turn'],
    r.know.map((k) => `| ${cell(k.owner)} | ${cell(k.content)} | ${cell(k.class)} | ${cell(k.turn)} |`));
  if (r.rel.length) out['RELATIONSHIPS.md'] = table(['source', 'target', ...AXES, 'turn'],
    r.rel.map((e) => `| ${cell(e.src)} | ${cell(e.tgt)} | ${AXES.map((a) => cell(e.axes[a])).join(' | ')} | ${cell(e.turn)} |`));
  if (r.thread.length) out['THREADS.md'] = table(['id', 'status', 'hook', 'turn'],
    r.thread.map((t) => `| ${cell(t.id)} | ${cell(t.status)} | ${cell(t.hook)} | ${cell(t.turn)} |`));
  if (r.world.length) out['WORLD.md'] = table(['subject', 'fact', 'class', 'valid_from', 'valid_to'],
    r.world.map((w) => `| ${cell(w.subject)} | ${cell(w.fact)} | ${cell(w.class)} | ${cell(w.valid_from)} | ${cell(w.valid_to)} |`));
  if (r.journal.length) out['JOURNAL.md'] = table(['event', 'turn', 'salience'],
    r.journal.map((j) => `| ${cell(j.event)} | ${cell(j.turn)} | ${cell(j.salience)} |`));
  if (r.scene.length) out['SCENES.md'] = table(['scene', 'status', 'local_day', 'position', 'turn'],
    r.scene.map((s) => `| ${cell(s.scene)} | ${cell(s.status)} | ${cell(s.local_day)} | ${cell(s.position)} | ${cell(s.turn)} |`));
  if (r.front.length) out['FRONTS.md'] = table(['id', 'tag', 'stage', 'clock', 'max', 'last_moved'],
    r.front.map((f) => `| ${cell(f.id)} | ${cell(f.tag)} | ${cell(f.stage)} | ${cell(f.clock)} | ${cell(f.max)} | ${cell(f.last_moved)} |`));
  return out;
}
