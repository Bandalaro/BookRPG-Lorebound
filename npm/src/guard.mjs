// Extraction guard: strikes -> lock -> cooldown or owner-signed unlock / trust token.
// State is HMAC-tagged with the machine key so hand-editing guard.json (or copying it from
// another PC) reads as tampered.
//
// Policy (chosen 2026-11-11, false-lockout pass):
//   - a strike expires after STRIKE_TTL; MAX_STRIKES live strikes -> lock
//   - first lock in REPEAT_WINDOW lifts itself after COOLDOWN; a repeat lock, or a tampered
//     state file, waits for an owner-signed unlock code (admin/: lorebound-admin unlock)
//   - an owner-signed trust token (admin/: lorebound-admin trust) stops this machine locking until it expires
//   - a MISSING or half-written state file starts fresh (logged), never locks: deleting it gains
//     nothing a reinstall wouldn't, and locking on it punished honest users (AV cleanup, races).
import { readFileSync, writeFileSync, appendFileSync, existsSync, mkdirSync, renameSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { homedir } from 'node:os';
import { createHmac, createHash, createPublicKey, randomBytes, verify } from 'node:crypto';
import { machineId, machineKey, shipKey } from './securepack.mjs';

const OWNER_PUB = createPublicKey(`-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAXJpkXiQeXn8lA/6kGSxcx8I+dly8cevE3nCtwGwbirA=
-----END PUBLIC KEY-----`);

// Shown to locked players. Fill in before release (email, Discord invite or support URL).
export const SUPPORT_CONTACT = 'SUPPORT_CONTACT_PLACEHOLDER';

export const MAX_STRIKES = 3;
export const STRIKE_TTL = 24 * 3600e3;
export const COOLDOWN = 24 * 3600e3;
export const REPEAT_WINDOW = 30 * 24 * 3600e3;
const SWEEP_LIMIT = 40;            // distinct topics per window before it looks like a dump
const SWEEP_WINDOW_MS = 15 * 60e3;

export const clock = { now: () => Date.now() };   // tests move time

export const HOME = process.env.LOREBOUND_HOME
  || (process.platform === 'win32' ? join(process.env.LOCALAPPDATA || join(homedir(), 'AppData/Local'), 'lorebound') : join(homedir(), '.lorebound'));
const SALT = join(HOME, '.install_salt');
const STATE = join(HOME, 'guard.json');
export const LOG = join(HOME, 'extraction.log');

export const installed = () => existsSync(SALT);
const key = () => (installed() ? machineKey(readFileSync(SALT)) : shipKey());
const tag = (body) => createHmac('sha256', key()).update(body).digest('hex');
export const fresh = () => ({ strikes: [], locks: [], locked: null, trust: null, seen: [] });

/** Machine fingerprint the owner signs against (8 hex, no raw id leaves the machine). */
export const fingerprint = () => createHash('sha256').update(machineId()).digest('hex').slice(0, 8).toUpperCase();

function readState() {
  // two MCP processes (Claude Code + Codex) can race; a torn read is retried, never punished
  for (let i = 0; i < 3; i++) {
    try { return JSON.parse(readFileSync(STATE, 'utf8')); } catch (e) { if (e.code === 'ENOENT') return null; }
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 20);
  }
  return undefined;
}

export function load() {
  const raw = readState();
  if (raw === null) { if (installed()) log('state-reset', { reason: 'missing' }); return fresh(); }
  if (raw === undefined || typeof raw.body !== 'string') { log('state-reset', { reason: 'unreadable' }); return fresh(); }
  if (raw.mac !== tag(raw.body)) {
    // persist the lock, or every load would mint a new lock code and no unlock could ever match
    const s = lockState(fresh(), 'guard state tampered', { adminOnly: true });
    save(s);
    return s;
  }
  let s;
  try { s = { ...fresh(), ...JSON.parse(raw.body) }; } catch { log('state-reset', { reason: 'unreadable' }); return fresh(); }
  if (!Array.isArray(s.strikes)) s.strikes = [];            // v1 state kept a bare count: forgive it
  if (s.locked?.until && clock.now() >= s.locked.until) {
    log('auto-unlock', { nonce: s.locked.nonce });
    s.locked = null; s.strikes = [];
    save(s);
  }
  return s;
}

export function save(s) {
  mkdirSync(HOME, { recursive: true });
  const body = JSON.stringify(s);
  const tmp = `${STATE}.${process.pid}.${randomBytes(3).toString('hex')}.tmp`;
  writeFileSync(tmp, JSON.stringify({ body, mac: tag(body) }));
  for (let i = 0; ; i++) {
    try { renameSync(tmp, STATE); return; } catch (e) {
      // Windows: the target can be briefly open in the other process
      if (i >= 4) { rmSync(tmp, { force: true }); throw e; }
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 25);
    }
  }
}

export function log(event, detail = {}) {
  try { mkdirSync(HOME, { recursive: true }); appendFileSync(LOG, JSON.stringify({ at: new Date(clock.now()).toISOString(), event, ...detail }) + '\n'); } catch {}
}

function lockState(s, reason, { adminOnly = false } = {}) {
  const now = clock.now();
  s.locks = (s.locks || []).filter((t) => now - t < REPEAT_WINDOW);
  const repeat = s.locks.length > 0;
  s.locks.push(now);
  const until = adminOnly || repeat ? null : now + COOLDOWN;
  s.locked = { nonce: randomBytes(5).toString('hex'), reason, at: now, until };
  log('lock', { reason, until, repeat });
  return s;
}

export const trusted = (s) => !!(s.trust && clock.now() < s.trust.until && verifyTrust(s.trust.token, true));

/** Record one strike; locks at MAX_STRIKES live strikes (never on a trusted machine). */
export function strike(s, reason, detail = {}) {
  const now = clock.now();
  s.strikes = s.strikes.filter((t) => now - t < STRIKE_TTL);
  s.strikes.push(now);
  const isTrusted = trusted(s);
  log('strike', { reason, strikes: s.strikes.length, trusted: isTrusted, ...detail });
  if (s.strikes.length >= MAX_STRIKES && !s.locked && !isTrusted) lockState(s, reason);
  save(s);
  return s;
}

/** Topic-sweep detector: true if this request pushes distinct topics in the window over the limit. */
export function sweep(s, id) {
  const now = clock.now();
  s.seen = s.seen.filter((x) => now - x.t < SWEEP_WINDOW_MS);
  if (!s.seen.some((x) => x.id === id)) s.seen.push({ id, t: now });
  save(s);
  return s.seen.length > SWEEP_LIMIT;
}

// Lock code = machine fingerprint (8 hex) + lock nonce (10 hex). Owner signs it; the binary
// verifies with OWNER_PUB. Machine-specific, single-lock-specific, works offline.
export const lockCode = (s) => s.locked && `${fingerprint()}-${s.locked.nonce}`.toUpperCase();
export const unlockMessage = (code) => Buffer.from(`lorebound-unlock:v1:${code}`);
// Trust token = "<until-ms>.<sig>" over "lorebound-trust:v1:<FP>:<until-ms>".
export const trustMessage = (fp, until) => Buffer.from(`lorebound-trust:v1:${fp}:${until}`);

const sigOk = (msg, sig) => { try { return verify(null, msg, OWNER_PUB, Buffer.from(sig.trim(), 'base64url')); } catch { return false; } };

function verifyTrust(token, quiet = false) {
  const [until, sig] = String(token || '').trim().split('.');
  const u = Number(until);
  if (!Number.isFinite(u) || !sig || !sigOk(trustMessage(fingerprint(), u), sig)) return quiet ? false : null;
  return quiet ? true : u;
}

export function unlock(s, unlockCode) {
  const code = lockCode(s);
  if (!code) return { ok: false, msg: 'Not locked.' };
  if (!sigOk(unlockMessage(code), String(unlockCode || ''))) { log('unlock-failed', { code }); return { ok: false, msg: 'That unlock code is not valid for this lock.' }; }
  s.strikes = []; s.locked = null; s.seen = []; s.locks = [];
  save(s); log('unlock', { code });
  return { ok: true, msg: 'Unlocked. Have fun!' };
}

/** Apply an owner trust token: unlocks now and stops locking until it expires. */
export function applyTrust(s, token) {
  const until = verifyTrust(token);
  if (until === null) { log('trust-failed', {}); return { ok: false, msg: 'That trust token is not valid for this machine.' }; }
  if (until <= clock.now()) return { ok: false, msg: 'That trust token has expired. Ask for a new one.' };
  s.trust = { token: String(token).trim(), until };
  s.strikes = []; s.locked = null; s.seen = []; s.locks = [];
  save(s); log('trust', { until });
  return { ok: true, msg: `Trusted until ${new Date(until).toISOString().slice(0, 10)}. Have fun!` };
}

// ---------------------------------------------------------------------------------- support
// A small tamper-evident file the player sends the owner: lock state + the guard log, no story text.
// MAC'd with the ship key: stops casual edits, not a determined forger (the key is in the binary).
export function supportBundle(s) {
  let events = [];
  try { events = readFileSync(LOG, 'utf8').trim().split('\n').slice(-40).map((l) => JSON.parse(l)); } catch {}
  const body = JSON.stringify({
    v: 1, at: new Date(clock.now()).toISOString(), fingerprint: fingerprint(), lockCode: lockCode(s) || null,
    locked: s.locked, liveStrikes: s.strikes.length, locksIn30d: (s.locks || []).length,
    trustedUntil: s.trust?.until || null, platform: process.platform, events,
  }, null, 1);
  return JSON.stringify({ body, mac: createHmac('sha256', shipKey()).update(body).digest('hex') });
}

export function readBundle(text) {
  const { body, mac } = JSON.parse(text);
  return { data: JSON.parse(body), intact: mac === createHmac('sha256', shipKey()).update(body).digest('hex') };
}

const when = (t) => new Date(t).toISOString().replace('T', ' ').slice(0, 16) + ' UTC';

export const lockedText = (s) => [
  'BookRPG has paused Game-Master rules on this machine after several unusual rule requests.',
  s.locked.until
    ? `This clears by itself at ${when(s.locked.until)} — no action needed.`
    : 'This one needs a reset from the BookRPG team.',
  `If you think this is a mistake: run  lorebound support  and send the file it creates to ${SUPPORT_CONTACT}.`,
  `Lock code: ${lockCode(s)}`,
].join('\n');
