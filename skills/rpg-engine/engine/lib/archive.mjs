// archive.mjs — detection (READ-ONLY) + the guarded book-archive move (WRITE, --write only).
// Detection reports what SHOULD be archived/cleaned. The write-half (archiveBook) performs the
// copy->verify->delete book move: it is dry-run by default, backs up TURNS/ before any mutation,
// and deletes a source turn file ONLY after the copy is byte-verified. Never invents content —
// it moves already-committed turn files only; missing data is flagged upstream, never filled.
import { readdirSync, statSync, readFileSync, copyFileSync, mkdirSync, rmSync, cpSync } from 'node:fs';
import { join } from 'node:path';
import * as md from './md.mjs';

const BLOAT_BYTES = 100 * 1024;   // a save-root file this big that isn't canonical is a GC candidate

// Canonical top-level files a normal save carries (everything else large in the root = suspect).
const CANONICAL = new Set([
  'STATE.md', 'CHARACTER.md', 'CAMPAIGN.md', 'WORLD.md', 'NPCS.md', 'FACTIONS.md', 'RELATIONSHIPS.md',
  'KNOWLEDGE.md', 'JOURNAL.md', 'THREADS.md', 'CHRONICLE.md', 'GM_SECRET.md', 'DICE.md', 'INDEX.md',
  'GAZETTEER.md', 'SYNC.md', 'COMMANDS.md', 'START-HERE.md', 'PATCHWORK.md',
]);

// Turn files sitting directly in TURNS/ (not yet rolled into a book-NN/). >=50 => archive the oldest block.
export function looseTurns(gameDir) {
  const base = join(gameDir, 'TURNS');
  let ents; try { ents = readdirSync(base, { withFileTypes: true }); } catch { return { count: 0, nums: [], shouldArchive: false }; }
  const nums = ents.filter((e) => e.isFile() && /^T?\d{4}\.md$/i.test(e.name))
    .map((e) => parseInt(e.name.match(/(\d{4})/)[1], 10)).sort((a, b) => a - b);
  return { count: nums.length, nums, shouldArchive: nums.length >= 50 };
}

// For each completed 50-turn block up to last_turn, is there a book-NN/_SUMMARY.md? Report gaps.
export function bookGaps(gameDir) {
  const last = md.highestTurn(gameDir);
  const base = join(gameDir, 'TURNS');
  const haveSummary = new Set();
  let ents; try { ents = readdirSync(base, { withFileTypes: true }); } catch { ents = []; }
  for (const e of ents) if (e.isDirectory() && /book-(\d+)/i.test(e.name)) {
    try { statSync(join(base, e.name, '_SUMMARY.md')); haveSummary.add(parseInt(e.name.match(/book-(\d+)/i)[1], 10)); } catch { /* no summary */ }
  }
  const gaps = [];
  for (let block = 1; block * 50 <= last; block++) if (!haveSummary.has(block)) {
    gaps.push({ book: block, turns: `T${String((block - 1) * 50 + 1).padStart(4, '0')}-T${String(block * 50).padStart(4, '0')}` });
  }
  return gaps;
}

// Oversized non-canonical files in the save root (the THREAD-ARCHIVE / TRACE dump bloat).
export function bloat(gameDir, { bytes = BLOAT_BYTES } = {}) {
  let ents; try { ents = readdirSync(gameDir, { withFileTypes: true }); } catch { return []; }
  const out = [];
  for (const e of ents) {
    if (!e.isFile() || CANONICAL.has(e.name)) continue;
    let sz; try { sz = statSync(join(gameDir, e.name)).size; } catch { continue; }
    if (sz >= bytes) out.push({ file: e.name, kb: Math.round(sz / 1024) });
  }
  return out.sort((a, b) => b.kb - a.kb);
}

export function report(gameDir) {
  return { loose: looseTurns(gameDir), bookGaps: bookGaps(gameDir), bloat: bloat(gameDir) };
}

// --- WRITE-HALF: the guarded copy->verify->delete book move (SAFETY PROTOCOL §7) ---

const BLOCK = 50;   // turns per book

// Byte-identical compare of two files (the verify gate before any delete).
function sameBytes(a, b) {
  try { return readFileSync(a).equals(readFileSync(b)); } catch { return false; }
}

// Move the OLDEST completed BLOCK of loose turns in TURNS/ into TURNS/book-NN/.
// Dry-run by default: returns the plan, writes nothing. With {write:true}: backs up TURNS/ to a
// fresh TURNS.bak-<ts> dir first (or refuses), then for each turn copy -> verify bytes -> delete
// source. A verify mismatch ABORTS immediately, leaving the source intact (never delete first).
// Idempotent: nothing loose for the block (already archived) -> {changed:false}.
export function archiveBook(gameDir, { write = false, verify = sameBytes } = {}) {
  const turnsDir = join(gameDir, 'TURNS');
  const loose = looseTurns(gameDir);               // nums of files directly in TURNS/
  const nums = loose.nums;
  if (!nums.length) return { ok: true, changed: false, dryRun: !write, reason: 'no loose turns' };

  // Oldest completed block = the first block boundary fully covered by loose turns.
  const block = Math.ceil(nums[0] / BLOCK);
  const lo = (block - 1) * BLOCK + 1, hi = block * BLOCK;
  const inBlock = nums.filter((n) => n >= lo && n <= hi);
  if (nums[0] > hi || !inBlock.length) return { ok: true, changed: false, dryRun: !write, reason: 'no loose turns in oldest block' };
  if (!nums.includes(hi)) return { ok: true, changed: false, dryRun: !write, reason: `block ${block} incomplete (need through T${String(hi).padStart(4, '0')})` };

  const bookDir = join(turnsDir, `book-${String(block).padStart(2, '0')}`);
  const plan = inBlock.map((n) => {
    const name = `T${String(n).padStart(4, '0')}.md`;
    return { num: n, from: join(turnsDir, name), to: join(bookDir, name) };
  });

  if (!write) {
    return { ok: true, changed: true, dryRun: true, book: block, moved: plan.map((p) => p.num) };
  }

  // Backup-first or refuse (SAFETY PROTOCOL §7.2).
  const backup = join(gameDir, `TURNS.bak-${Date.now()}`);
  try { cpSync(turnsDir, backup, { recursive: true }); }
  catch (e) { return { ok: false, changed: false, dryRun: false, reason: `backup failed, refusing to mutate: ${e.message}` }; }

  mkdirSync(bookDir, { recursive: true });
  const moved = [];
  for (const p of plan) {
    copyFileSync(p.from, p.to);                    // copy
    if (!verify(p.from, p.to)) {                   // verify BEFORE delete (injectable for tests)
      try { rmSync(p.to, { force: true }); } catch { /* best-effort cleanup of the bad copy */ }
      return { ok: false, changed: moved.length > 0, dryRun: false, backup, moved, reason: `verify mismatch on T${String(p.num).padStart(4, '0')} — aborted before delete` };
    }
    rmSync(p.from, { force: true });               // delete source ONLY after verify passes
    moved.push(p.num);
  }
  return { ok: true, changed: true, dryRun: false, book: block, backup, moved };
}
