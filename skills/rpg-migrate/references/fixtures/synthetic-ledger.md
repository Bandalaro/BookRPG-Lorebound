# TEST FIXTURE — NOT A PRODUCTION HOP
<!--
This file exists ONLY to exercise rpg-migrate's documented transform-ordering (MIGRATIONS.md#contract (b))
and safety-flag HALT logic (`step.flag != safe → pre-flight HALT`). It is NEVER appended to the production
[`MIGRATIONS.md`](../MIGRATIONS.md) ## Hops, which stays "none yet — 0.10 floor". It fabricates no real
schema bump. See REQUIREMENTS.md ## Out-of-Scope "do not fabricate hops" fence (LEDG-03, D12-01): the ledger
is authored by humans; rpg-migrate executes it, it does not write it. The 0.08/0.09 versions below are
synthetic test values with no production meaning.
-->

Authored to the production [`MIGRATIONS.md`](../MIGRATIONS.md) `## Entry template` shape so the test
asserts the SKILL's documented LOGIC, not a shipped migration. Two ordered `safe` steps exercise MIG-03
(ordered transforms); one `requires_review` step exercises MIG-06 (ambiguous → pre-flight HALT).

## Entry

**Entry header:** `from: 0.08` · `to: 0.10`

**Per-file schema-delta table** (synthetic — test values only):

| file | field | change | from-shape → to-shape |
|---|---|---|---|
| STATE.md | `watch_flag` | add | `<absent>` → `watch_flag: bool` |
| STATE.md | `integrity` | add | `<absent>` → `integrity: enum(ok|unverified|unverified-portable)` |

**Transform steps** (ordered; resolved by `from → to` adjacency, NEVER by file order):

| from | to | step | flag | guard | description |
|---|---|---|---|---|---|
| 0.08 | 0.09 | add STATE.watch_flag | safe | `grep -q 'watch_flag' STATE.md` | add the watch_flag field defaulting false |
| 0.09 | 0.10 | add STATE.integrity | safe | `grep -q 'integrity' STATE.md` | add the integrity field defaulting ok |
| 0.10 | 0.11 | reclassify legacy KNOWLEDGE rows | requires_review | `grep -q 'reclassified-0.11' KNOWLEDGE.md` | ambiguous step — MIG-06 pre-flight HALT target |

<!--
Ordering is the test (MIG-03): step `0.08→0.09` MUST precede step `0.09→0.10` by the chain-resolution
adjacency walk (MIGRATIONS.md#contract (b)), never by file-row order. Each `safe` step carries a greppable
idempotency guard (contract (d)): guard true → already applied → skip (no-op), so re-running the chain is safe.

The third step is flagged `requires_review` (ambiguous step — MIG-06 pre-flight HALT target): the pre-flight
scan's `step.flag != safe → pre-flight HALT` rule fires BEFORE any file is written, so the save is
byte-identical after the halted run.
-->
