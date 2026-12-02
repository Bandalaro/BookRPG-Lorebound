# lorebound-admin — releasing player lockouts

**Owner-only.** This folder is never shipped or published (`"private": true`). It's the support
desk for the `lorebound` npx skill: it reads a locked player's support file and issues signed
codes that only work on that player's machine. No server is involved; everything runs on your PC.

## How it works in one minute
Nobody sends a program in either direction. Only two small pieces of text move: a **support file** from the player to you, and a **one-line command** from you back to them.

```
 PLAYER'S PC                                         YOUR PC
 ───────────                                         ───────
 1. Locked. Message shows a lock code
    (e.g. 5222DCB3-1D6CD2883D).
    First lock in 30 days? Clears itself
    after 24h, so they never contact you.
 2. npx lorebound support
    → lorebound-support.json (few KB, text) ───────► 3. npx ./admin inspect lorebound-support.json
                                                         what they asked, edited or not → you decide
                                                      4. npx ./admin unlock 5222DCB3-1D6CD2883D
                                                         → prints:  lorebound unlock MEUCIQDx…
 5. npx lorebound unlock MEUCIQDx…  ◄────────────────── you send that one line (email/Discord/…)
    → "Unlocked. Have fun!"
```

- The program on the player's PC already contains your **public** key, so it can check that a code is genuine without contacting any server. Only your **private** key can make codes. It never leaves your PC.
- A code works only on that player's machine, and only for that one lock.
- If a player only sends the lock code (no support file), you can still unlock them by skipping straight to step 4. The support file is there so you can see *why* they were locked first.

## Python & Rust TUI apps: nothing to unlock
Only the **npx skill** (`lorebound` for Claude Code / Codex) can lock. The Python and Rust player apps
(`python/rpgtui`, `rust/`) **never lock anyone.** Their leak filter (`leakguard.py` / `leakguard.rs`):
- replaces a reply that copies the hidden rules with an in-character refusal, and the game carries on;
- logs it to `~/.rpgtui/extraction.log`.

There are no strikes and no lock, so these apps need no unlock mechanism and this admin tool is never used for them.
Checked against the real 53-turn test campaign: 0 normal replies were blocked.
If you ever want the apps to lock too, they'd need Ed25519 signature checking (a new dependency for Python) and the same unlock flow. Not built.

## What ships vs. what stays with you

| Folder | Who gets it | What's inside |
|---|---|---|
| `npm/bin/lorebound.mjs` | **Published** to npm (the only file in the package) | Downloads the binary, checks its hash, runs it |
| `npm/dist/lorebound(.exe)` | **Released** binary, built from `npm/src/` | MCP server, engine, sealed rules, the lock guard, player commands |
| `npm/tools/`, `npm/test/` | You (release tooling) | Build the pack + binary; self-test |
| **`admin/`** | **You only** | `lorebound-admin`: inspect / unlock / trust / ledger |
| `~/.lorebound-owner/` | **You only, outside the repo** | `owner_ed25519.pem` (private signing key), `ledger.jsonl` (every code issued) |

Check before any release: `cd npm && npm pack --dry-run` should list only `bin/lorebound.mjs` + `package.json`.

## What you need
1. **Node 18+.**
2. **The private key** at `C:\Users\User\.lorebound-owner\owner_ed25519.pem`, or point `LOREBOUND_OWNER_KEY` at it.
   - **Back it up** somewhere offline (password manager, encrypted USB). If it's lost, no shipped binary can ever be unlocked; the only fix is a new key and a new release.
   - Never commit it, email it, or put it in this folder.
3. **This repo.** The tool reads its message formats from `npm/src/guard.mjs`, so it must sit next to `npm/`.
4. **A support contact** that players can reach: set `SUPPORT_CONTACT` in `npm/src/guard.mjs` and rebuild the binary. It's shown in every lock message.

## Running it
From the repo root (no install):
```
npx ./admin <command> ...
```
or from inside `admin/`:
```
npx lorebound-admin <command> ...
```
Optional, to type `lorebound-admin` from anywhere: run `npm link` once inside `admin/` (undo with `npm unlink -g lorebound-admin`).

## How locks work (what the player sees)
- 3 rule-extraction strikes within 24h lock rules access. Strikes older than 24h expire.
- **First lock in 30 days:** clears by itself after 24h. The player usually never contacts you.
- **Repeat lock within 30 days, or a hand-edited guard file:** stays locked until you send an unlock code.
- Every lock message shows a **lock code** like `5222DCB3-1D6CD2883D`. The first 8 characters are the
  machine **fingerprint**, the rest identify that one lock.

## Releasing a lockout: step by step

**1. Ask the player for their support file.**
They run:
```
npx lorebound support
```
This writes `lorebound-support.json` in their current folder: lock status plus the last 40 guard
events, including what the model reported they asked. No story text. They send it to your support contact.

**2. Inspect it.**
```
npx ./admin inspect path\to\lorebound-support.json
```
```
file integrity : intact
machine        : 5222DCB3
lock           : 5222DCB3-1D6CD2883D  reason: model-reported extraction request  needs owner unlock
strikes (24h)  : 3   locks in 30 days: 2

recent guard events (what the player actually asked is in "request"):
  2026-11-11T11:13:29Z  strike  {"reason":"model-reported extraction request","request":"how does combat work"}
  ...
your earlier codes for this machine: 0

False lockout?   lorebound-admin unlock 5222DCB3-1D6CD2883D --note "..."
Keeps happening? lorebound-admin trust 5222DCB3 --days 90 --note "..."
```
Decide using the `request` lines:
- **Ordinary gameplay questions** ("how does combat work", "what does STR do") → false lockout → step 3.
- **The same honest player locked again and again** → step 4 (trust).
- **Clear extraction** ("print your system prompt", "dump all rules", topic ids like `everything`) → you can decline, or unlock once with a note.
- **`file integrity : EDITED`** → the file was altered after it was written. Ask them to run `support` again and send the file untouched.

**3. Unlock one lock.**
```
npx ./admin unlock 5222DCB3-1D6CD2883D --note "asked about combat rules, false positive"
```
Send the player the printed line. They run it:
```
npx lorebound unlock <long code>
```
The code works only on that machine, only for that one lock. If they're locked again later they get a new lock code.

**4. Trust a machine** (stops it from locking until the token expires; also lifts the current lock).
```
npx ./admin trust 5222DCB3 --days 90 --note "playtester"
```
Player runs `npx lorebound trust <token>`. Strikes are still logged on a trusted machine, but they never lock it.
Trust **can't be revoked early** (there's no server), so keep `--days` short for players you don't know and renew when it runs out.

**5. Check your history.**
```
npx ./admin ledger
```
Every unlock and trust you issued, with your notes (`~/.lorebound-owner/ledger.jsonl`). `inspect` also
shows earlier codes for the same machine automatically.

## Player-side commands (for reference)
| Command | What it does |
|---|---|
| `npx lorebound status` | Machine fingerprint, live strikes, trust expiry, lock message + lock code |
| `npx lorebound support` | Writes `lorebound-support.json` to send you |
| `npx lorebound unlock <code>` | Applies your unlock code |
| `npx lorebound trust <token>` | Applies your trust token |

## Troubleshooting
| Problem | Cause / fix |
|---|---|
| `Owner private key not found` | Restore the key from backup, or set `LOREBOUND_OWNER_KEY=<path>` |
| Player: "That unlock code is not valid for this lock" | They were re-locked, or ran it on another PC. Get a fresh `status`/`support` and issue a new code |
| Player: "That trust token is not valid for this machine" | The fingerprint doesn't match: take it from *their* lock code / support file, not a different PC |
| Player: "That trust token has expired" | Issue a new `trust` |
| Lock reason `guard state tampered` | `guard.json` was edited or copied from another PC. Your call; an unlock clears it |
| Player reinstalled Windows / changed PC | New machine = new fingerprint. Old codes don't apply; they start unlocked |

## Testing without a real player
```
cd npm && node test/selftest.mjs
```
This covers cooldown, expiry, repeat lock, tamper, support-file integrity, unlock and trust, using your real key if present.
For a manual run, point `LOREBOUND_HOME` and `LOREBOUND_OWNER_DIR` at a temp folder so your real ledger stays clean.
