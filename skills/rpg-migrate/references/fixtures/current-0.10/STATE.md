# STATE  — maps to UNIVERSAL_RPG_SAVE v0.3

# fixture: HOP INPUT since 2026-11-30 — engine_version 0.10 now detects as `hop` (0.10 → 0.11, MIGRATIONS.md ## Hops).
# Was the MIG-07 currency target; MIG-07 now uses fixtures/current-0.11. Original note:
# fixture: current/no-op — engine_version == 0.10 (MIG-07 post-sync currency target)
# A correctly-stamped STATE projection: engine_version equals the current floor 0.10 →
# taxonomy state `current` → clean NO-OP (report only, save untouched). This is the
# post-migration currency reference MIG-07 asserts against: after a successful migration the
# stamp is current, and rpg-sync carries it forward (never reverts it).
# See references/acceptance-tests.md MIG-07.

| field | value |
|---|---|
| campaign_id | current-vale-keep |
| character_id | ios-renn |
| engine_version | 0.10 |
| save_revision | 1 |
| last_turn | T0000 |
| absolute_day | 0 |
| world_date | "Keep Year 1, Bloom 1, 09:00" |
| hero_age | 30 |
| scene | the keep gate at mid-morning |
| present | @protagonist@keep-gate |
| position | location=keep-gate, standing=under the portcullis |
| life_state | alive |
| dp | 5 |
| resources | coin=10 |
| tracks | health=5 |
| conditions | — |
| rng_cursor | 0 |
| open_decision | "admit the petitioner or hold the gate?" |
| last_event | "Ios opened the keep gate for the morning petitions." |
| checkpoint_reason | "Genesis boundary" |
| reroll_available | false |
| character_locked | true |
| integrity | ok |

# engine_version == 0.10 == the current floor. Detection classifies this `current` → no-op;
# the MIGRATION-REPORT exit path is `no-op` and carries NO backup path (backup only on
# success/halt).
