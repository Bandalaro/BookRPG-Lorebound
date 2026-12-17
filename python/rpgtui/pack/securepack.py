"""Shared keyed, authenticated blob cipher — the one crypto primitive the skill/asset
blobs AND the save tamper-evidence chain ([[phase2-graph-recall]] validator) ride on.

Replaces the old repeating-32-byte XOR (breakable by frequency analysis on JSON, and
unauthenticated — a flipped byte went undetected). This is encrypt-then-MAC over an
HMAC-SHA256 counter-mode keystream: proper stream cipher + tamper detection, built from
stdlib only (hmac/hashlib) so Python, Rust (sha2/hmac crates), and Node (crypto) all agree
byte-for-byte on the same wire format.

HONEST CEILING (posture A, client-side, offline): the APP_SECRET is embedded in this file,
so a reader of the SOURCE can still derive the ship key — this stops casual blob inspection
and tampering, not a determined reverse-engineer. Two levers raise the floor:
  - decrypt-to-RAM only (callers never write plaintext to disk), and
  - machine-bound keys (derive_key with the install salt) so a blob copied to another
    machine won't open — the only offline anti-redistribution lever there is.
True protection remains server-side, which this project has declined. See skillpack.py.

Wire format (little brother of AES-GCM):  MAGIC | nonce(16) | ciphertext | tag(32)
"""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path

MAGIC = b"RPS2"                                  # RpgPack v2; v1 was raw XOR (no magic)
SALT_NAME = ".install_salt"                      # written by the installer next to the blob
# embedded as two masked halves joined at runtime, so it isn't one plain string in the compiled
# .pyd (free Nuitka stores constants unencrypted). Value unchanged; see ceiling above.
APP_SECRET = bytes(a ^ b for a, b in zip(bytes.fromhex("5812cdc370a89011f6f01b9f6ebe5ad53bd9dd9cdad68f81fb3952e7433e5a12ba32097ca0a73bfdfdaaf4a018a046d2"),
                                         bytes.fromhex("2a62aab705c1bd61979370b2188c77e70bebebb1beb9a2ef944d7f842b5f3475df1f660e8dc557929fd9d9c26ac527b9")))


def _hmac(key: bytes, msg: bytes) -> bytes:
    return hmac.digest(key, msg, "sha256")   # one-shot C path; same bytes as hmac.new(...).digest()


def _xor(a: bytes, b: bytes) -> bytes:
    """a XOR b (equal length) as one big-int op: the per-byte loop held the GIL for seconds on the asset pack and
    froze the UI while it unpacked (render-performance.md)."""
    return (int.from_bytes(a, "big") ^ int.from_bytes(b, "big")).to_bytes(len(a), "big")


def _keystream(k_enc: bytes, nonce: bytes, n: int) -> bytes:
    """HMAC-SHA256 in counter mode — n bytes of pseudorandom keystream: block i = HMAC(k_enc, nonce || u32be(i)).
    Blocks 1.. are exactly PBKDF2-HMAC-SHA256(k_enc, salt=nonce, 1 iteration): its T_i = HMAC(P, S || u32be(i)) from
    i = 1. So OpenSSL makes them in C, the same bytes as securepack.rs. The per-block Python loop took ~13 s on the
    48 MB asset pack and stalled every game start (render-performance.md)."""
    first = _hmac(k_enc, nonce + b"\0\0\0\0")
    return first[:n] if n <= 32 else first + hashlib.pbkdf2_hmac("sha256", k_enc, nonce, 1, n - 32)


def ship_key() -> bytes:
    """The build/ship key: derived from the embedded secret alone. The packer seals with
    this; Rust (blob compiled in) and dev Python open with it."""
    return _hmac(APP_SECRET, b"ship")


def machine_id() -> bytes:
    """Stable per-machine value for binding a blob to this install. Windows MachineGuid
    (the standard stable id); falls back to hostname off-Windows / if the registry is
    unreadable. ponytail: hostname fallback is weaker (survives rename? no) — fine, the
    whole scheme is casual-resistance only."""
    try:
        import winreg  # Windows-only stdlib
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Microsoft\Cryptography") as k:
            guid, _ = winreg.QueryValueEx(k, "MachineGuid")
            return str(guid).encode("utf-8")
    except Exception:
        import platform
        return (platform.node() or "unknown-host").encode("utf-8")


def derive_key(salt: bytes = b"") -> bytes:
    """Machine-bound key: HMAC(ship_key, machine_id || salt). A blob sealed under this won't
    open on another machine (different MachineGuid) — the offline anti-redistribution lever.
    salt is a random per-install value the installer stores alongside the re-wrapped blob."""
    return _hmac(ship_key(), machine_id() + salt)


def seal(data: bytes, key: bytes) -> bytes:
    """Encrypt-then-MAC. Random 16-byte nonce; returns MAGIC|nonce|ct|tag."""
    k_enc = _hmac(key, b"enc")
    k_mac = _hmac(key, b"mac")
    nonce = os.urandom(16)
    ct = _xor(data, _keystream(k_enc, nonce, len(data)))
    tag = _hmac(k_mac, nonce + ct)
    return MAGIC + nonce + ct + tag


def open_(blob: bytes, key: bytes) -> bytes:
    """Verify tag (constant-time) then decrypt. Raises ValueError on tamper/wrong key."""
    if len(blob) < len(MAGIC) + 16 + 32 or blob[:len(MAGIC)] != MAGIC:
        raise ValueError("not a v2 pack blob")
    body = blob[len(MAGIC):]
    nonce, ct, tag = body[:16], body[16:-32], body[-32:]
    k_enc = _hmac(key, b"enc")
    k_mac = _hmac(key, b"mac")
    if not hmac.compare_digest(tag, _hmac(k_mac, nonce + ct)):
        raise ValueError("blob failed authentication (tampered, or wrong machine/key)")
    return _xor(ct, _keystream(k_enc, nonce, len(ct)))


def rewrap(blob: bytes, old_key: bytes, new_key: bytes) -> bytes:
    """Open under old_key, re-seal under new_key. The installer calls this once at install
    time (ship_key -> machine-bound derive_key(salt)) so the on-disk blob is machine-locked."""
    return seal(open_(blob, old_key), new_key)


def installed_salt(pkg_dir: Path) -> bytes | None:
    """The per-install salt file, present ONLY after a real install ran rewrap. Absent in the
    dev tree and in a fresh build — so dev/testing never hits the machine-bound path."""
    p = Path(pkg_dir) / SALT_NAME
    return p.read_bytes() if p.is_file() else None


def bind_install(pkg_dir: Path | None = None, blob_names: tuple[str, ...] = ("skillpack.blob", "prompts.blob")) -> bool:
    """Installer step (run once at install time): machine-lock the ship-sealed blobs.

    Generates a random per-install salt, rewraps each blob from the ship key to the
    machine-bound derive_key(salt), then writes SALT_NAME so open_pack() takes the
    machine path. A blob copied to another machine won't open (different MachineGuid).
    Idempotent: if the salt already exists the install is already bound, so skip.
    pkg_dir defaults to this module's folder (where the installed blobs live)."""
    pkg_dir = Path(pkg_dir) if pkg_dir else Path(__file__).resolve().parent.parent
    if (pkg_dir / SALT_NAME).is_file():
        return False  # already bound
    salt = os.urandom(16)
    mkey = derive_key(salt)
    for name in blob_names:
        p = pkg_dir / name
        if p.is_file():
            p.write_bytes(rewrap(p.read_bytes(), ship_key(), mkey))
    (pkg_dir / SALT_NAME).write_bytes(salt)
    return True


def open_pack(blob: bytes, pkg_dir: Path) -> bytes:
    """Dev-safe open order: machine-bound key when an install-salt is present (installed app),
    else the ship key (your build output / repack). An installed blob copied to another machine
    fails both (MachineGuid differs; ship key can't open a machine-sealed blob) -> won't open."""
    salt = installed_salt(pkg_dir)
    if salt is not None:
        try:
            return open_(blob, derive_key(salt))
        except ValueError:
            pass  # fall through to ship key (harmless: a machine-sealed blob still won't open)
    return open_(blob, ship_key())


# ============================ self-check ============================

def _demo() -> None:
    key = ship_key()
    msg = b'{"skill/SKILL.md":"the crown jewels","a":"\\u2014 multibyte ok"}' * 50

    blob = seal(msg, key)
    assert blob[:4] == MAGIC
    assert open_(blob, key) == msg, "round-trip"

    # authentication: any flipped byte in the body is detected
    bad = bytearray(blob); bad[20] ^= 1
    try:
        open_(bytes(bad), key); assert False, "tamper not caught"
    except ValueError:
        pass

    # wrong key does not open (and is not silently garbage)
    try:
        open_(blob, _hmac(APP_SECRET, b"other")); assert False, "wrong key opened"
    except ValueError:
        pass

    # not a repeating-XOR: two seals of the same text differ (random nonce)
    assert seal(msg, key) != seal(msg, key), "nonce randomizes ciphertext"

    # the C keystream (PBKDF2 blocks 1..) is byte-identical to the per-block HMAC counter definition (securepack.rs)
    k, nonce = os.urandom(32), os.urandom(16)
    for n in (0, 1, 31, 32, 33, 64, 1000):
        ref = b"".join(_hmac(k, nonce + i.to_bytes(4, "big")) for i in range(-(-n // 32)))[:n]
        assert _keystream(k, nonce, n) == ref, f"keystream n={n}"

    # keystream is not the old 32-byte-repeating XOR: ct has no period-32 structure
    ct = seal(b"A" * 128, key)[4 + 16:-32]
    assert ct[:32] != ct[32:64], "keystream does not repeat every 32 bytes"

    # machine-bound rewrap round-trips; a different-machine key fails to open
    salt = os.urandom(16)
    mkey = derive_key(salt)
    rw = rewrap(blob, key, mkey)
    assert open_(rw, mkey) == msg, "machine-bound rewrap opens on this machine"
    wrong_machine = _hmac(ship_key(), b"some-other-machine-guid" + salt)
    try:
        open_(rw, wrong_machine); assert False, "opened on wrong machine"
    except ValueError:
        pass

    # bind_install: rewraps blobs in place, writes the salt, is idempotent, and open_pack opens after
    import tempfile
    d = Path(tempfile.mkdtemp())
    try:
        (d / "skillpack.blob").write_bytes(seal(b'{"x":1}', ship_key()))
        assert bind_install(d, ("skillpack.blob",)) is True, "first bind runs"
        assert (d / SALT_NAME).is_file(), "salt written"
        assert open_pack((d / "skillpack.blob").read_bytes(), d) == b'{"x":1}', "open_pack after bind"
        assert bind_install(d, ("skillpack.blob",)) is False, "idempotent: already bound"
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)

    print("securepack self-check OK — HMAC-CTR encrypt-then-MAC, auth, nonce, machine-bind, bind_install")


if __name__ == "__main__":
    _demo()
