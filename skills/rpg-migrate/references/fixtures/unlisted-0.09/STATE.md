# STATE  — maps to UNIVERSAL_RPG_SAVE v0.3

# fixture: PLANTED GAP — STATE.integrity omitted (MIG-04 target)
# Minimal schema-valid STATE projection stamped at an OLDER engine_version (0.09).
# 0.09 is present + well-formed but below the 0.10 floor and has no `from == 0.09` ledger
# entry → taxonomy state `unlisted` → HALT "no migration path" (backup-free). See
# references/acceptance-tests.md MIG-01/MIG-04/MIG-05.
# One required STATE field from schema-current.md ## Field templates is deliberately OMITTED:
# `integrity` (enum(ok|unverified|unverified-portable)) is absent so the reconcile diff
# flags exactly one named missing field. Do NOT add an `integrity` row to this fixture.

| field | value |
|---|---|
| campaign_id | unlisted-ridge-watch |
| character_id | mara-venn |
| engine_version | 0.09 |
| save_revision | 1 |
| last_turn | T0000 |
| absolute_day | 0 |
| world_date | "Founding Year 1, Thaw 1, 08:00" |
| hero_age | 24 |
| scene | the ridge watchpost at first light |
| present | @protagonist@watchpost |
| position | location=ridge-watchpost, standing=at the parapet |
| life_state | alive |
| dp | 5 |
| resources | rations=3 |
| tracks | health=5 |
| conditions | — |
| rng_cursor | 0 |
| open_decision | "hold the watch or descend to the valley?" |
| last_event | "Mara took the dawn watch at the ridge." |
| checkpoint_reason | "Genesis boundary" |
| reroll_available | false |
| character_locked | true |

# PLANTED GAP: schema-current.md ## Field templates → STATE lists `integrity:
# enum(ok|unverified|unverified-portable)` as a required field. It is intentionally ABSENT
# above so MIG-04's reconcile diff reports exactly one missing field (STATE.integrity).
