# engine/ — deterministic Node layer for the RPG-Engine skill

**Developer/OOC only. Nothing here is ever shown to a player (CODE-01).**

The skill is pure `.md`; the model enforces its rules by prose and drifts. This layer is the part a
program can enforce for real — over the SAME `.md` files, which remain the single source of truth. No
database: canon is the `.md`; any index under `.cache/` is a disposable cache rebuilt from it.

Pure Node stdlib, no dependencies, `node >=18`. Node is preferred because it is present wherever Claude
Code and Codex run (Python often is not — e.g. not on PATH on the author's machine).

## Usage

```
node engine/cli.mjs validate <game_dir> [--json]
node engine/cli.mjs preflight <game_dir> [--json]
```

Exit `0` clean, `1` on errors, `2` on bad invocation. `npm test` (or `node engine/test/selftest.mjs`)
runs the self-check.

`preflight` runs validate + project + famine + experience-contract review read-only before each advancing turn. Exit 1/status
`blocked` means structural errors or projection drift. Exit 0/status `review-required` still requires
Director review of fired signals, missing coverage, actual initiative, scene delivery, and usable
reward value. It does not certify narrative quality. Legacy missing tags remain unknown; no save
rewrite or migration is performed. New Close metadata `npc_initiative: npc:id, npc:other` (or `none`)
counts actual initiated moves; arbitrary NPC mentions no longer reset that detector.

## Layout

```
engine/
  cli.mjs            single entry / dispatch
  lib/
    md.mjs           shared .md parsing (tables + colon-field STATE + turn-file walk)
    validate.mjs     read-only structural validator (ports+extends scripts/rpg_validate.py)
  test/
    selftest.mjs     assert-based: clean save passes, 6 bug classes caught
  .cache/            derived indexes, gitignored — NEVER canon
```

## What `validate` catches (proven against a real 747-turn save)

numbering gaps · misfiled turn files (outside `TURNS/`) · duplicate turn numbers · duplicate hard-single
STATE keys · missing/non-numeric `save_revision` · `save_revision`/`last_turn`/count disagreement ·
`last_turn` lag · `engine_version` mismatch · missing `[Tnnnn]` provenance · default-deny KNOWLEDGE class ·
JOURNAL/THREADS staleness · THREADS >20 open · DICE `rng_cursor` drift / stale boilerplate / out-of-order.

It parses the REAL conventions: `STATE.md` as `key: value` lines (not a table) and turn files named
`TNNNN.md` — both of which the Python validator mishandled (it would find zero turns).

## CODE-01 — the firewall

All output here (paths, `*.mjs`, exit codes, dice/`T`/`margin`, DP, salience, clock values, `rng_cursor`,
`GM_SECRET.arc.*`) is **internal**. It feeds the Director (stages 1–2) and Bookkeeper (stage 9) only, never
a player-facing reply. On tool error or missing runtime, degrade silently to by-hand prose. The only
sanctioned player surface is an explicit OOC command (`/validate`, `/doctor`). See `integrity.md` §9.

## Roadmap (not yet built)

`project` (Bookkeeper: idempotent op-apply + replay + save-enforcement), `prng`+`resolution` (replayable
rolls, margin/DP math), `recall` (scoped packet assembler), `clocks` (fronts/need/desperation/PACE/
timelines), `graph`+`query` (port the Python who-knows-what firewall), `archive` (book rollup + GC),
`migrate`, `audit`, `testrunner` (the 43 static acceptance greps). Build order and contracts: each returns
numbers/bools/ids; the Director alone turns them into fiction.

When CAMPAIGN.md has an explicit experience_primary, preflight checks the latest six consecutive committed turns for experience_offered and experience_delivered Close tags. A missing primary opportunity emits a review signal; it never forces an encounter. Missing tags or brief contract are unknown coverage. The Director compares tags with actual scenes and player choice.
