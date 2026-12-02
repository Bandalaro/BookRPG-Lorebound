#!/usr/bin/env node
// lorebound-admin — OWNER-ONLY support desk for locked players. Never shipped, never published
// (package.json is "private"). See admin/README.md.
//   lorebound-admin inspect <lorebound-support.json>          read a player's support file
//   lorebound-admin unlock  <LOCK-CODE> [--note "..."]          lift one lock
//   lorebound-admin trust   <FINGERPRINT> [--days 90] [--note "..."]
//                                                              no locks on that machine until expiry
//   lorebound-admin ledger                                      every code you've issued
// Signs with ~/.lorebound-owner/owner_ed25519.pem (override: LOREBOUND_OWNER_KEY).
// Message formats come from the shipped guard (../npm/src/guard.mjs) so the two can't drift.
import { readFileSync, appendFileSync, existsSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { homedir } from 'node:os';
import { createPrivateKey, sign } from 'node:crypto';
import { unlockMessage, trustMessage, readBundle } from '../npm/src/guard.mjs';

const OWNER = process.env.LOREBOUND_OWNER_DIR || join(homedir(), '.lorebound-owner');
const KEY = process.env.LOREBOUND_OWNER_KEY || join(OWNER, 'owner_ed25519.pem');
const LEDGER = join(OWNER, 'ledger.jsonl');
const argv = process.argv.slice(2);
const [cmd, target] = argv;
const flag = (name, dflt) => { const i = argv.indexOf(`--${name}`); return i > 0 && argv[i + 1] ? argv[i + 1] : dflt; };
const note = flag('note', '');

const die = (msg) => { console.error(msg); process.exit(1); };
const key = () => {
  if (!existsSync(KEY)) die(`Owner private key not found at ${KEY}.\nRestore it from your backup (or set LOREBOUND_OWNER_KEY). Without it no unlock or trust code can be issued.`);
  return createPrivateKey(readFileSync(KEY));
};
const record = (entry) => { mkdirSync(OWNER, { recursive: true }); appendFileSync(LEDGER, JSON.stringify({ at: new Date().toISOString(), ...entry }) + '\n'); };

switch (cmd) {
  case 'unlock': {
    const code = (target || '').toUpperCase();
    if (!/^[0-9A-F]{8}-[0-9A-F]{10}$/.test(code)) die('usage: lorebound-admin unlock <LOCK-CODE like 1A2B3C4D-0123456789> [--note "..."]');
    const sig = sign(null, unlockMessage(code), key()).toString('base64url');
    record({ action: 'unlock', code, note });
    console.log(`Send this to the player:\n\n  lorebound unlock ${sig}\n`);
    break;
  }
  case 'trust': {
    const fp = (target || '').toUpperCase();
    const days = Number(flag('days', 90));
    if (!/^[0-9A-F]{8}$/.test(fp) || !(days > 0 && days <= 3650)) die('usage: lorebound-admin trust <FINGERPRINT (8 hex, first part of the lock code)> [--days 90] [--note "..."]');
    const until = Date.now() + days * 864e5;
    const token = `${until}.${sign(null, trustMessage(fp, until), key()).toString('base64url')}`;
    record({ action: 'trust', fingerprint: fp, until: new Date(until).toISOString(), note });
    console.log(`Send this to the player (valid ${days} days, also lifts any current lock):\n\n  lorebound trust ${token}\n`);
    break;
  }
  case 'inspect': {
    if (!target || !existsSync(target)) die('usage: lorebound-admin inspect <path to lorebound-support.json>');
    let b;
    try { b = readBundle(readFileSync(target, 'utf8')); } catch { die('Not a Lorebound support file (could not parse).'); }
    const d = b.data;
    console.log(`file integrity : ${b.intact ? 'intact' : 'EDITED — do not trust the contents'}`);
    console.log(`written        : ${d.at}   platform: ${d.platform}`);
    console.log(`machine        : ${d.fingerprint}${d.trustedUntil ? `   trusted until ${new Date(d.trustedUntil).toISOString().slice(0, 10)}` : ''}`);
    console.log(`lock           : ${d.locked ? `${d.lockCode}  reason: ${d.locked.reason}  ${d.locked.until ? `auto-clears ${new Date(d.locked.until).toISOString()}` : 'needs owner unlock'}` : 'not locked'}`);
    console.log(`strikes (24h)  : ${d.liveStrikes}   locks in 30 days: ${d.locksIn30d}`);
    console.log('\nrecent guard events (what the player actually asked is in "request"):');
    for (const e of d.events) {
      const { at, event, ...rest } = e;
      console.log(`  ${at}  ${event.padEnd(14)} ${JSON.stringify(rest)}`);
    }
    const prior = existsSync(LEDGER) ? readFileSync(LEDGER, 'utf8').trim().split('\n').filter((l) => l.includes(d.fingerprint)) : [];
    console.log(`\nyour earlier codes for this machine: ${prior.length}${prior.length ? '\n  ' + prior.join('\n  ') : ''}`);
    if (d.locked) {
      console.log(`\nFalse lockout?   lorebound-admin unlock ${d.lockCode} --note "..."`);
      console.log(`Keeps happening? lorebound-admin trust ${d.fingerprint} --days 90 --note "..."`);
    }
    break;
  }
  case 'ledger': {
    console.log(existsSync(LEDGER) ? readFileSync(LEDGER, 'utf8') : '(no codes issued yet)');
    break;
  }
  default:
    die('usage: lorebound-admin <inspect <file> | unlock <LOCK-CODE> | trust <FINGERPRINT> [--days N] | ledger>  [--note "..."]');
}
