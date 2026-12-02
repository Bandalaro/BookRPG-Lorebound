//! v2 pack cipher — HMAC-SHA256 counter-mode, encrypt-then-MAC. Decode side only:
//! the exe opens its compiled-in ship-key blob at startup. Byte-for-byte compatible
//! with python/rpgtui/pack/securepack.py — APP_SECRET, key derivations and the wire format
//! (MAGIC | nonce(16) | ciphertext | tag(32)) MUST stay identical across both.
//!
//! Ceiling (see securepack.py): APP_SECRET is embedded here too, so this stops casual
//! blob inspection/tampering, not a determined reverse-engineer. The Rust blob is
//! compiled into the exe (include_bytes!), so there is no per-install rewrap on this
//! side — machine-binding is a Python-install-only lever. True protection = server-side.
use hmac::{Hmac, Mac};
use sha2::Sha256;

type HmacSha256 = Hmac<Sha256>;

const MAGIC: &[u8] = b"RPS2";
// Embedded as two masked halves joined at runtime (black_box stops constant folding), so the
// secret is never one plain string in the exe. Value unchanged — parity tests below.
const SECRET_M: [u8; 48] = [88, 18, 205, 195, 112, 168, 144, 17, 246, 240, 27, 159, 110, 190, 90, 213, 59, 217, 221, 156, 218, 214, 143, 129, 251, 57, 82, 231, 67, 62, 90, 18, 186, 50, 9, 124, 160, 167, 59, 253, 253, 170, 244, 160, 24, 160, 70, 210];
const SECRET_X: [u8; 48] = [42, 98, 170, 183, 5, 193, 189, 97, 151, 147, 112, 178, 24, 140, 119, 231, 11, 235, 235, 177, 190, 185, 162, 239, 148, 77, 127, 132, 43, 95, 52, 117, 223, 31, 102, 14, 141, 197, 87, 146, 159, 217, 217, 194, 106, 197, 39, 185];
fn app_secret() -> [u8; 48] {
    let m = std::hint::black_box(SECRET_M);
    std::array::from_fn(|i| m[i] ^ SECRET_X[i])
}

fn hmac(key: &[u8], msg: &[u8]) -> [u8; 32] {
    let mut m = HmacSha256::new_from_slice(key).expect("hmac accepts any key length");
    m.update(msg);
    m.finalize().into_bytes().into()
}

/// Build/ship key, derived from the embedded secret alone — matches ship_key() in Python.
pub fn ship_key() -> [u8; 32] {
    hmac(&app_secret(), b"ship")
}

/// HMAC-SHA256 counter mode: n bytes of keystream from (nonce || big-endian u32 counter).
fn keystream(k_enc: &[u8], nonce: &[u8], n: usize) -> Vec<u8> {
    let mut out = Vec::with_capacity(n + 32);
    let mut counter: u32 = 0;
    while out.len() < n {
        let mut msg = Vec::with_capacity(nonce.len() + 4);
        msg.extend_from_slice(nonce);
        msg.extend_from_slice(&counter.to_be_bytes());
        out.extend_from_slice(&hmac(k_enc, &msg));
        counter = counter.wrapping_add(1);
    }
    out.truncate(n);
    out
}

/// Verify the tag (constant-time) then decrypt. `None` on wrong format / tamper / wrong key.
pub fn open(blob: &[u8], key: &[u8]) -> Option<Vec<u8>> {
    if blob.len() < MAGIC.len() + 16 + 32 || &blob[..MAGIC.len()] != MAGIC {
        return None;
    }
    let body = &blob[MAGIC.len()..];
    let nonce = &body[..16];
    let ct = &body[16..body.len() - 32];
    let tag = &body[body.len() - 32..];

    let k_enc = hmac(key, b"enc");
    let k_mac = hmac(key, b"mac");

    let mut mac = HmacSha256::new_from_slice(&k_mac).expect("hmac accepts any key length");
    mac.update(nonce);
    mac.update(ct);
    mac.verify_slice(tag).ok()?; // constant-time; bails on mismatch

    let ks = keystream(&k_enc, nonce, ct.len());
    Some(ct.iter().zip(ks.iter()).map(|(c, s)| c ^ s).collect())
}

/// Encrypt-then-MAC with a fresh nonce — inverse of `open` (world packs are sealed in Rust too).
pub fn seal(data: &[u8], key: &[u8]) -> Vec<u8> {
    let nonce = nonce16();
    let ks = keystream(&hmac(key, b"enc"), &nonce, data.len());
    let mut body = nonce.to_vec();
    body.extend(data.iter().zip(ks.iter()).map(|(d, s)| d ^ s));
    let tag = hmac(&hmac(key, b"mac"), &body);
    let mut out = MAGIC.to_vec();
    out.extend_from_slice(&body);
    out.extend_from_slice(&tag);
    out
}

/// 16 unique bytes from the OS-seeded std hasher keys + time + pid.
/// ponytail: the nonce only has to be unique (it's public), not secret; add getrandom if that changes.
fn nonce16() -> [u8; 16] {
    use std::hash::{BuildHasher, Hasher};
    let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0);
    let mut n = [0u8; 16];
    for (i, half) in n.chunks_mut(8).enumerate() {
        let mut h = std::collections::hash_map::RandomState::new().build_hasher();
        h.write_u128(t);
        h.write_u32(std::process::id());
        h.write_usize(i);
        half.copy_from_slice(&h.finish().to_le_bytes());
    }
    n
}

/// Raw HMAC-SHA256, for keys derived outside this module (world packs).
pub fn hmac_sha256(key: &[u8], msg: &[u8]) -> [u8; 32] {
    hmac(key, msg)
}

const B64: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

/// Standard base64 (with padding) — for assets.blob entries and DPAPI'd config secrets.
pub fn b64_encode(data: &[u8]) -> String {
    let mut out = String::with_capacity(data.len().div_ceil(3) * 4);
    for c in data.chunks(3) {
        let n = (c[0] as u32) << 16 | (*c.get(1).unwrap_or(&0) as u32) << 8 | *c.get(2).unwrap_or(&0) as u32;
        for i in 0..4 {
            out.push(if i <= c.len() { B64[(n >> (18 - 6 * i) & 63) as usize] as char } else { '=' });
        }
    }
    out
}

pub fn b64_decode(s: &str) -> Option<Vec<u8>> {
    let mut out = Vec::with_capacity(s.len() * 3 / 4);
    let (mut acc, mut bits) = (0u32, 0);
    for ch in s.bytes().filter(|b| !b.is_ascii_whitespace() && *b != b'=') {
        acc = acc << 6 | B64.iter().position(|&b| b == ch)? as u32;
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push((acc >> bits) as u8);
        }
    }
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn b64_round_trip() {
        for s in [&b""[..], b"f", b"fo", b"foo", b"foob", b"fooba", b"foobar", &[0u8, 255, 128, 7][..]] {
            assert_eq!(b64_decode(&b64_encode(s)).unwrap(), s);
        }
        assert_eq!(b64_encode(b"foobar"), "Zm9vYmFy");
        assert_eq!(b64_decode("Zm9vYg==").unwrap(), b"foob");
        assert!(b64_decode("not*base64").is_none());
    }

    // Parity vectors generated by python/rpgtui/pack/securepack.py under ship_key().
    // Regenerate: python -c "from rpgtui import securepack as s; pt=b'cross-impl parity \xe2\x80\x94 ok'; \
    //   print(s.ship_key().hex()); print(s.seal(pt, s.ship_key()).hex())"
    const PY_SHIPKEY: &str =
        "267233809b853e8a12d329837a6a1ad06caeef0f8cffc3049ee9e396bbfa29c7";
    const PY_VECTOR: &str = "525053325ea7f5b3f11d5017dcffa01edd251fb2c81a375920346b77b0119cb6\
        bc7cc5a182da6874fda487ec0b212291bca37bb8ba3e71cf9e8e78d12f7405495b610b5bbd843b59ca4ed942";
    const PLAINTEXT: &[u8] = b"cross-impl parity \xe2\x80\x94 ok";

    #[test]
    fn ship_key_matches_python() {
        assert_eq!(hex::encode(ship_key()), PY_SHIPKEY);
    }

    #[test]
    fn opens_python_sealed_blob() {
        let blob = hex::decode(PY_VECTOR).unwrap();
        assert_eq!(open(&blob, &ship_key()).as_deref(), Some(PLAINTEXT));
    }

    #[test]
    fn rejects_bad_magic_and_tamper() {
        assert!(open(b"not-a-blob-at-all-but-long-enough-xxxxxxxxxxxxxxxxxxxxxxxx", &ship_key()).is_none());
        let mut bad = hex::decode(PY_VECTOR).unwrap();
        let n = bad.len() - 1;
        bad[n] ^= 1; // flip a tag byte
        assert!(open(&bad, &ship_key()).is_none());
    }
}
