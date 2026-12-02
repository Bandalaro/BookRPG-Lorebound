# MIG tests — migration self-checks

Run these against the committed fixtures under [`fixtures/`](./fixtures/) to confirm the rpg-migrate
pipeline actually holds the version-detect, HALT, ordering, and reconcile contracts — not just that they
are written down. Mirrors the engine's own [`acceptance-tests.md`](../../rpg-engine/references/acceptance-tests.md)
A1..A26 house style: each test has a setup (the fixture), an action (the pipeline step under test), and an
invariant that MUST hold. Every MIG test states its EXACT before/after field value or file state, so a
reviewer verifies pass/fail by reading the committed fixtures — WITHOUT re-running the agent. Keep expected
vs observed separate. Behavior is referenced BY POINTER: [`SKILL.md`](../SKILL.md) steps,
[`MIGRATIONS.md#contract`](./MIGRATIONS.md#contract), and the engine gate anchors are cited, not restated.

| # | Scenario | Invariant that must hold |
|---|---|---|
| MIG-01 | **Version detection** — `unlisted-0.09` + `absent-version` fixtures | Detect reads `STATE.engine_version` FIRST ([`MIGRATIONS.md#contract`](./MIGRATIONS.md#contract) (a)); never infers from content; `CAMPAIGN.engine_ref` is confirmation-only. `0.09` → `unlisted`; missing stamp → `absent`. |
| MIG-02 | **Backup-before-mutate** — documented would-migrate path | Per [`SKILL.md`](../SKILL.md) step 2, the backup copy→verify-count GATES transform (step 4): transform MUST NOT start unless the backup file-count verify passed. |
| MIG-03 | **Ordered transforms** — `synthetic-ledger.md` | The two `safe` steps apply in `from → to` chain order — `0.08→0.09` BEFORE `0.09→0.10` ([`MIGRATIONS.md#contract`](./MIGRATIONS.md#contract) (b)), never by file order; each guard is greppable (contract (d)). |
| MIG-04 | **Reconcile-catches-a-gap** — `unlisted-0.09` | Reconcile (step 5) diffs against [`schema-current.md`](./schema-current.md) and FLAGS the planted gaps (missing `STATE.integrity`, stray `STRAY.md`) — never auto-fills (RECON-01). Save left zero-diff. |
| MIG-05 | **Unknown-version HALT** — `absent-version` + `unlisted-0.09` | `absent` → HALT "no version stamp"; `unlisted` → HALT "no migration path" ([`MIGRATIONS.md#contract`](./MIGRATIONS.md#contract) (c)); BOTH backup-free → save byte-identical. |
| MIG-06 | **Ambiguous-step HALT** — `synthetic-ledger.md` | The `requires_review` step trips pre-flight (step 3) `step.flag != safe → pre-flight HALT` BEFORE any write; save byte-identical. |
| MIG-07 | **Post-sync version currency + gate** — `current-0.11` + engine gate anchors | Engine gate HARD-STOPs on version mismatch and routes to rpg-migrate; after a successful migration the stamp reads `0.11` (the current floor); rpg-sync carries it forward, never reverts. `current-0.10` is now the `0.10 → 0.11` hop input, not current. |

---

## MIG-01 — version detection

**Fixtures:** [`fixtures/unlisted-0.09/STATE.md`](./fixtures/unlisted-0.09/STATE.md),
[`fixtures/absent-version/STATE.md`](./fixtures/absent-version/STATE.md).

**Setup:** two committed saves at known version states.
**Action:** detect (step 1) reads the version stamp.

**Invariant:** detect reads `STATE.engine_version` FIRST, before any other action, per
[`MIGRATIONS.md#contract`](./MIGRATIONS.md#contract) (a). Content is never inferred; `CAMPAIGN.engine_ref`
is read for confirmation only, never as the detection source.

**Before/after (exact):**
- `unlisted-0.09/STATE.md` has `engine_version | 0.09` → classified `unlisted` (no ledger entry where
  `from == 0.09`; below the `0.10` floor). Note: its `CAMPAIGN.engine_ref` reads `...-v0.09` but is NOT the
  detection source.
- `absent-version/STATE.md` has NO version-stamp field at all (grep for the field name returns zero rows) →
  classified `absent`. Note: its `CAMPAIGN.engine_ref` reads `...-v0.10`, yet detection still classifies
  `absent` because the STATE stamp — the sole source — is missing.

**Read-only:** n/a (detection reads, never writes).

## MIG-02 — backup-before-mutate

**Fixture:** documented would-migrate path (no real hop exists to run live — the production ledger has zero
hops, so this is an honest documentation-assertion in the engine A-test manual-read style).

**Setup:** a save that resolves to an applicable hop (hypothetical; today the ledger is at the `0.10` floor).
**Action:** backup (step 2) runs its copy→verify-count before transform (step 4).

**Invariant:** per [`SKILL.md`](../SKILL.md) step 2, the backup copy→verify-count GATES the transform step:
transform MUST NOT start unless the backup file-count verify passed. If the count does not match, the
pipeline HALTs and step 4 never begins (SAFE-01).

**Before/after:** before — source folder has N files; after a passing backup — the dated backup has exactly N
files and the transform is cleared to begin. On a count mismatch: transform MUST NOT start, HALT to report,
`backup path` recorded.

**Manual-read procedure:** confirm [`SKILL.md`](../SKILL.md) step 2 states the verify is a gate and step 4
depends on it. **Pass condition:** the gate language is present and transform is downstream of it.

## MIG-03 — ordered transforms

**Fixture:** [`fixtures/synthetic-ledger.md`](./fixtures/synthetic-ledger.md) (TEST-ONLY — not a production
hop; the production [`MIGRATIONS.md`](./MIGRATIONS.md) ## Hops stays "none yet").

**Setup:** a synthetic ledger with two ordered `safe` steps authored to the `## Entry template`.
**Action:** transform (step 4) resolves and applies the chain.

**Invariant:** the two `safe` steps apply in `from → to` chain-resolution order by the
[`MIGRATIONS.md#contract`](./MIGRATIONS.md#contract) (b) adjacency walk — NEVER by file-row order; each step's
idempotency guard (contract (d)) is greppable so "guard true → already applied → skip" is reviewer-confirmable.

**Before/after (exact):**
- Step rows, in required apply order: `0.08 → 0.09` (`add STATE.watch_flag`, guard
  `grep -q 'watch_flag' STATE.md`) applies FIRST; `0.09 → 0.10` (`add STATE.integrity`, guard
  `grep -q 'integrity' STATE.md`) applies SECOND.
- The order is fixed by adjacency (`start=0.08` → find `from==0.08` → set `start=0.09` → find `from==0.09`),
  not by the order rows happen to sit in the file.
- Idempotency: after both steps apply, re-running the chain finds each guard true → skips → mutates nothing.

## MIG-04 — reconcile-catches-a-gap

**Fixture:** [`fixtures/unlisted-0.09/`](./fixtures/unlisted-0.09/).

**Setup:** an `unlisted` save carrying one planted missing field and one planted stray file.
**Action:** the reconcile step (5) diffs the save against [`schema-current.md`](./schema-current.md).

**Invariant:** reconcile FLAGS every gap (missing field, unexpected file) — it NEVER auto-fills (RECON-01).

**Before/after (exact):**
- [`schema-current.md`](./schema-current.md) ## Field templates → STATE lists `integrity`; the fixture OMITS
  it → reconcile flags "missing field STATE.integrity". (Confirm: `grep -c '^| integrity ' STATE.md` → 0.)
- `STRAY.md` is NOT in [`schema-current.md`](./schema-current.md) ## Required file-set → reconcile flags
  "unexpected file STRAY.md".
- Because the fixture is `unlisted`, detection HALTs backup-free at step 1 — the pipeline never reaches the
  reconcile-mutate path, so the save is never modified.

**Zero-diff sentinel (SC#3):** the fixture-as-committed equals the fixture-after-halt byte-for-byte —
`diff <fixture-as-committed> <fixture-after-halt>` is empty by construction (backup-free HALT, no write).

## MIG-05 — unknown-version HALT

**Fixtures:** [`fixtures/absent-version/`](./fixtures/absent-version/),
[`fixtures/unlisted-0.09/`](./fixtures/unlisted-0.09/).

**Setup:** two saves at HALT taxonomy states.
**Action:** detect (step 1) applies the 5-state taxonomy ([`MIGRATIONS.md#contract`](./MIGRATIONS.md#contract) (c)).

**Invariant:** `absent` → HALT "no version stamp" and `unlisted` → HALT "no migration path"; BOTH are
backup-free HALTs straight to the report — no backup taken, no field written.

**Before/after (exact):**
- Save is byte-identical after the halted run (zero-diff, SC#3) — no backup, no mutation.
- The MIGRATION-REPORT `backup path` field is ABSENT on a backup-free HALT (backup is recorded only on
  `success`/`halt`-with-backup paths; these taxonomy HALTs take no backup).
- Report `halt reason` reads exactly "no version stamp" (`absent`) / "no migration path" (`unlisted`).

## MIG-06 — ambiguous-step HALT

**Fixture:** [`fixtures/synthetic-ledger.md`](./fixtures/synthetic-ledger.md) (TEST-ONLY).

**Setup:** the synthetic ledger's third step is flagged `requires_review`.
**Action:** pre-flight scan (step 3) scans every resolved step's safety flag.

**Invariant:** the `requires_review`-flagged step trips `step.flag != safe → pre-flight HALT`
([`MIGRATIONS.md#contract`](./MIGRATIONS.md#contract)) BEFORE any file is written.

**Before/after (exact):**
- pre-flight HALT precedes transform (step 4), so NO mutation occurs → the save is byte-identical after the
  halted run (zero-diff, SC#3).
- The report names the `requires_review` flag as the HALT reason.

## MIG-07 — post-sync version currency + gate

**Fixture:** [`fixtures/current-0.11/STATE.md`](./fixtures/current-0.11/STATE.md) + the engine gate anchors.
(The old [`fixtures/current-0.10/`](./fixtures/current-0.10/STATE.md) now detects as the `0.10 → 0.11` hop
input, see [`MIGRATIONS.md`](./MIGRATIONS.md) `## Hops`.)

**Setup:** a correctly-stamped current save, plus the two engine version-gate anchors.
**Action:** (a) the engine gate; (b) post-migration stamp currency.

**Invariant:**
- (a) The engine gate HARD-STOPs on a version mismatch and routes to rpg-migrate. Cite the two anchors BY
  POINTER: [`rpg-engine/SKILL.md`](../../rpg-engine/SKILL.md) **P8 Step 2** (resume version gate) and
  **rule-14 Stage 0** (maintenance HARD-STOP on version mismatch). Not restated here.
- (b) After a successful migration the stamp is current.

**Before/after (exact):** `current-0.11/STATE.md` reads `engine_version | 0.11` == the current floor — the
post-sync currency reference. rpg-sync carries the stamp forward (it does not revert it): the stamp migrate
writes at [`SKILL.md`](../SKILL.md) step 7 survives the step-8 sync handoff unchanged. This fixture detects as
`current` → clean no-op, `backup path` absent.

---

## Zero-diff mechanism (SC#3)

MIG-04 / MIG-05 / MIG-06 all HALT on backup-free or pre-transform paths — detection HALTs (MIG-04/05) take no
backup and never reach a write; the pre-flight HALT (MIG-06) fires before transform. So the committed fixture
is byte-identical after a halted run. The RUNBOOK (12-02) proves this with a committed-fixture self-`diff`
sentinel (`diff <fixture-as-committed> <fixture-after-halt>` → empty) plus a grep confirming no
`MIGRATION-REPORT.md` `backup path` was written for a backup-free HALT.

## Synthetic-ledger note (LEDG-03)

[`fixtures/synthetic-ledger.md`](./fixtures/synthetic-ledger.md) is a test-only fixture used solely by
MIG-03 and MIG-06 to exercise documented transform-ordering + flag-HALT logic. It is NEVER appended to the
production [`MIGRATIONS.md`](./MIGRATIONS.md) ## Hops, which stays "none yet" — the production ledger
fabricates zero hops.
