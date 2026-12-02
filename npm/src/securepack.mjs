// JS port of python/rpgtui/pack/securepack.py (same wire format: RPS2|nonce16|ct|tag32,
// HMAC-SHA256 counter-mode, encrypt-then-MAC) with its OWN secret: the Python install
// ships its secret in plaintext, so the npm pack must not share it.
// ponytail: secret lives in the compiled binary — raises the bar, not a vault (see docs/features/skill-hardening.md).
import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { hostname } from 'node:os';

const MAGIC = Buffer.from('RPS2');
// Masked so `strings` on the binary doesn't hand it over. ponytail: obscurity, not secrecy.
const M = [0x5a, 0xc3, 0x91, 0x2e, 0x77];
const SECRET = Buffer.from([54,172,227,75,21,53,182,255,74,90,52,179,252,3,7,59,160,250,3,1,107,238,163,30,69,108,238,227,65,3,59,183,244,3,26,63,162,255,93,90,40,166,225,79,20,49].map((b, i) => b ^ M[i % M.length]));

const hmac = (key, msg) => createHmac('sha256', key).update(msg).digest();

function keystream(kEnc, nonce, n) {
  const out = [];
  for (let c = 0, len = 0; len < n; c++) {
    const ctr = Buffer.alloc(4); ctr.writeUInt32BE(c);
    const blk = hmac(kEnc, Buffer.concat([nonce, ctr]));
    out.push(blk); len += blk.length;
  }
  return Buffer.concat(out).subarray(0, n);
}
const xor = (a, b) => { const o = Buffer.alloc(a.length); for (let i = 0; i < a.length; i++) o[i] = a[i] ^ b[i]; return o; };

export const shipKey = () => hmac(SECRET, 'ship');

let _mid;
export function machineId() {
  if (_mid) return _mid;
  try {
    if (process.platform === 'win32') {
      const out = execFileSync('reg', ['query', 'HKLM\\SOFTWARE\\Microsoft\\Cryptography', '/v', 'MachineGuid'], { encoding: 'utf8', windowsHide: true });
      _mid = out.match(/MachineGuid\s+REG_SZ\s+(\S+)/)[1];
    } else if (process.platform === 'darwin') {
      const out = execFileSync('ioreg', ['-rd1', '-c', 'IOPlatformExpertDevice'], { encoding: 'utf8' });
      _mid = out.match(/"IOPlatformUUID" = "([^"]+)"/)[1];
    } else {
      _mid = execFileSync('cat', ['/etc/machine-id'], { encoding: 'utf8' }).trim();
    }
  } catch { _mid = hostname() || 'unknown-host'; }
  return _mid;
}
export const machineKey = (salt) => hmac(shipKey(), Buffer.concat([Buffer.from(machineId()), salt]));

export function seal(data, key) {
  const nonce = randomBytes(16);
  const ct = xor(data, keystream(hmac(key, 'enc'), nonce, data.length));
  return Buffer.concat([MAGIC, nonce, ct, hmac(hmac(key, 'mac'), Buffer.concat([nonce, ct]))]);
}

export function open(blob, key) {
  if (blob.length < 52 || !blob.subarray(0, 4).equals(MAGIC)) throw new Error('not a pack blob');
  const nonce = blob.subarray(4, 20), ct = blob.subarray(20, -32), tag = blob.subarray(-32);
  if (!timingSafeEqual(tag, hmac(hmac(key, 'mac'), Buffer.concat([nonce, ct])))) throw new Error('pack failed authentication');
  return xor(ct, keystream(hmac(key, 'enc'), nonce, ct.length));
}

export const rewrap = (blob, oldKey, newKey) => seal(open(blob, oldKey), newKey);
