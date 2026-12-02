---
name: rpg-migrate
description: Upgrade an rpg-engine save to the current schema through a nine-step pipeline — detect the save's version, back up the whole folder, pre-flight-scan every ledger step's safety flag, transform via the MIGRATIONS.md ledger only, reconcile against schema-current.md, verify the required file-set, stamp the new engine_version, hand off to rpg-sync, and write a report. Backup-first, HALT-and-report, never partial-mutate — any unsafe or ambiguous step stops before a single file is written and the backup is the rollback. A dry-run previews the plan without taking a backup or writing to the save. Every exit path writes a player-safe MIGRATION-REPORT.md. Trigger on "migrate my save", "upgrade my save", "version mismatch", or the rpg-engine version-gate.
---

# RPG-MIGRATE — upgrade a save to the current schema

Companion to [`rpg-engine`](../rpg-engine/SKILL.md). This skill upgrades an existing campaign folder to the
current save schema. It owns two references by relative path:
[`references/MIGRATIONS.md`](./references/MIGRATIONS.md) — the version-detection, chain-resolution, and HALT
contract ([`references/MIGRATIONS.md#contract`](./references/MIGRATIONS.md#contract)) — and
[`references/schema-current.md`](./references/schema-current.md) — the point-in-time schema snapshot the
reconcile step diffs against. The turn log (`TURNS/`) and `DICE.md` are source-of-truth; the projections
(`STATE.md`, `CHARACTER.md`, …) are what a migration may rewrite. Post-migration re-projection is handed to
[`rpg-sync`](../rpg-sync/SKILL.md), never done here.

**Hard boundary — ledger-only, backup-first, HALT-and-report, never partial-mutate.** Execute ONLY the
`MIGRATIONS.md` ledger steps for the resolved chain — never invent a transform (LEDG-03). **Back up the entire
save folder first (copy → verify file count); the backup must pass before any mutation** (SAFE-01). Any
unsafe or ambiguous step HALTs **before any file is written** — the save is never left partially mutated, and
the backup is the rollback (SAFE-02, SAFE-03). `TURNS/*.md` and `DICE.md` are source-of-truth and are NEVER
modified (SAFE-05). Every exit path writes a `MIGRATION-REPORT.md` (REP-01).

## When to run
- On a **version mismatch** surfaced by the rpg-engine version-gate (resume / rule-14).
- When the player asks to **migrate my save** / **upgrade my save**.
- **Dry-run first** when unsure what a migration would do.
- Note: the current ledger is `0.11` (one hop: 0.10 -> 0.11, see MIGRATIONS.md); a save already at `0.11` detects as
  `current` and takes the clean **no-op** path — report only, save untouched (SAFE-04).

## What it does (in order)

Nine ordered steps. Stamp is step 7, BEFORE the rpg-sync handoff at step 8 — this order is locked.

1. **Detect.** Read `STATE.engine_version` **FIRST**, before any other action, per
   [`references/MIGRATIONS.md#contract`](./references/MIGRATIONS.md#contract) (a). `CAMPAIGN.engine_ref` is
   read **for confirmation only**, never as the detection source. Resolve the hop chain by the contract's
   `from → to` adjacency walk (b). Apply the 5-state HALT taxonomy (c): `current` → continue to the
   no-op/report path; `absent` / `blank` / `unlisted` / `newer` → **backup-free HALT** straight to step 9
   (report), the save left exactly as found.
2. **Backup.** Copy the entire `games/<slug>/` save folder to a dated backup per [file-ops §0](../rpg-sync/references/file-ops.md) (
   **verify the backup file count equals the source file count**. Record the backup path for the report.
   **This verify is a gate: if the count does not match, HALT — the transform step (4) MUST NOT start.**
   (SAFE-01.) A dry-run skips this step entirely (see the Dry-run subsection).
3. **Pre-flight scan.** Scan every resolved ledger step's safety flag. Per the contract's rule
   `step.flag != safe → pre-flight HALT`: any step flagged `requires_review` or `destructive` HALTs the whole
   migration **before any file is written**; the flag names the reason in the report (SAFE-02, SAFE-03). On a
   HALT here the save is still untouched — the backup exists but no transform ran.
4. **Transform.** Execute ONLY the `MIGRATIONS.md` ledger steps for the resolved chain, in order (LEDG-03 —
   never invent one). For each step, run its greppable idempotency guard first: **guard true → step already
   applied → skip** (no error). If any step is unsafe or ambiguous at execution time, HALT — **never
   partial-mutate**; the backup is the rollback (SAFE-03). (Today: zero hops, so this step is a no-op for a
   `current` save.)
5. **Reconcile.** Diff the upgraded save against [`references/schema-current.md`](./references/schema-current.md).
   Flag every gap (missing field, unexpected file) — **flag, NEVER auto-fill** (RECON-01). Ensure every field
   a transform added carries correct provenance (a `[Tnnnn]` citation or a `migrated-from` marker) so
   rpg-sync's provenance sweep finds no orphan row (RECON-03).
6. **File-set verify.** Assert every required-current-schema file from `schema-current.md`'s
   `## Required file-set` is present; a missing required file is a reconciliation finding in the report
   (RECON-02).
7. **Stamp.** Write the new `engine_version` into `STATE.md`. This is the **last write to the save before
   handoff** (INT-01). Stamp happens at step 7, BEFORE the rpg-sync call at step 8 — so sync re-projects a
   save that is already version-current and cannot revert the stamp.
8. **Sync handoff.** Call [`rpg-sync`](../rpg-sync/SKILL.md) to re-project `STATE.md` / `CHARACTER.md`
   (INT-02). `engine_version` is a **migration-owned field that rpg-sync CARRIES FORWARD, not overwrites** —
   sync re-derives projections but preserves the stamp migrate just wrote (honors the locked stamp-before-sync
   decision). Re-check the SAFE-06 continuity invariants survive: gm-secret isolation
   (`unrecognized class → gm-secret [integrity.md §2]`), KNOWLEDGE default-deny classification, and the
   `THREADS open <= 20 [integrity.md §9g]` cap — flag violations, never auto-fix (SAFE-06).
9. **Report.** Write `MIGRATION-REPORT.md` (see `## MIGRATION-REPORT.md format`). This runs on **every** exit
   path (REP-01).

### Dry-run / preview (PREV-01)
A dry-run invocation runs detect (1), pre-flight (3), the transform **plan** (what step 4 WOULD apply), and
the reconcile diff (5) in a read-only way, then writes a `MIGRATION-REPORT.md` listing steps-that-would-apply
plus reconciliation flags — and **creates NO backup and writes NOTHING to the save folder** (it skips step 2
and the writes in steps 4, 7, and 8). The report's `exit path` is `dry-run` and carries no `backup path`.

## File-mutation rules

Per-file mutation class is derived from `schema-current.md`'s mutation-class column — that doc is the single
authority; the categories below (SAFE-05) are its summary:

- **read-only (NEVER modified):** `TURNS/*.md`, `DICE.md`, and `TURNS/book-NN/` archives — source-of-truth
  and sealed archives.
- **writable:** the projection / derived files (`STATE.md`, `CHARACTER.md`, `WORLD.md`, `KNOWLEDGE.md`,
  `THREADS.md`, `SCENES.md`, `RELATIONSHIPS.md`, etc.) — a migration may rewrite these per a ledger step.
- **LOCKED (read for confirmation only):** `CAMPAIGN.md`, `COMMANDS.md`, `START-HERE.md` — read `engine_ref`
  for confirmation, never written.

For the per-file class, consult [`references/schema-current.md`](./references/schema-current.md).

## MIGRATION-REPORT.md format

Every exit path writes this report (REP-01). **Player-safe rule (REP-02): any gm-secret is referenced by ID
only, never quoted verbatim.** Required fields:

- **start version** — the `engine_version` read in step 1.
- **exit path** — exactly one of: `success` / `halt` / `dry-run` / `no-op`.
- **steps applied** — the ledger steps run (or **steps-that-would-apply** for a dry-run).
- **halt reason** — each HALT's named reason (if any; from the pre-flight flag or the detect taxonomy).
- **reconciliation findings** — gaps and flags from steps 5–6.
- **backup path** — present on `success` and `halt`; **ABSENT** on `dry-run` and `no-op` (neither takes a
  backup).

Compact skeleton (the four `exit path` values are each greppable):

```
# MIGRATION-REPORT
start version: <engine_version>
exit path: success        # one of: success | halt | dry-run | no-op
steps applied: <list, or "would apply: ..." for dry-run>
halt reason: <none | the named flag/taxonomy reason>
reconciliation findings: <none | gaps/flags>
backup path: <path>       # present on success/halt; absent on dry-run/no-op
gm-secret refs: <by ID only, never quoted>
```

## Sub-agents

Fan out when the host has a sub-agent tool: one sub-agent per file to convert (after the version classification, which stays with you), in parallel; each returns the converted file text + its notes for MIGRATION-REPORT.md. YOU back up, verify and write every file. No sub-agent tool → convert file by file inline.

## Hard rules
- The ledger is the sole transform authority — invent nothing (LEDG-03).
- Back up (copy → verify count) before any mutation; a verify-fail blocks the transform step (SAFE-01).
- Any non-`safe` or ambiguous step → HALT before any write, never partial-mutate; the backup is the rollback
  (SAFE-02, SAFE-03).
- `TURNS/*.md` and `DICE.md` are never touched (SAFE-05).
- Stamp `engine_version` (step 7) before calling rpg-sync (step 8); rpg-sync carries `engine_version` forward,
  does not overwrite it (INT-01, INT-02).
- Every exit path writes a player-safe `MIGRATION-REPORT.md` — gm-secret by ID only (REP-01, REP-02).
- Reconciliation flags gaps, never auto-fills (RECON-01).
