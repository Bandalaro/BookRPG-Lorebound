# STATE  — maps to UNIVERSAL_RPG_SAVE v0.3

# fixture: PLANTED — version stamp field absent (MIG-01/MIG-05 target)
# A real save MINUS the version stamp: the version-stamp field is ENTIRELY ABSENT (not
# blank, not empty) → taxonomy state `absent` → HALT "no version stamp" (backup-free).
# See references/acceptance-tests.md MIG-01 (detection) and MIG-05 (unknown-version HALT).
# Do NOT add the version-stamp row to this fixture — its absence IS the test. (The field
# name is deliberately not written anywhere in this file so the required-file-set grep
# counts zero occurrences, proving true absence rather than a blank value.)

| field | value |
|---|---|
| campaign_id | absent-stamp-hollow |
| character_id | pell-aldra |
| save_revision | 1 |
| last_turn | T0000 |
| scene | the hollow road at dusk |
| present | @protagonist@hollow-road |
| life_state | alive |
| rng_cursor | 0 |

# PLANTED: no version-stamp line appears above. Detection (MIGRATIONS.md#contract (a))
# reads the STATE version stamp FIRST; a missing field classifies as `absent` → HALT, the
# save left exactly as found (no backup, no field written).
