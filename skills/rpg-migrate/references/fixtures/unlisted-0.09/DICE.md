# DICE — append-only roll ledger (unlisted-0.09 fixture)

# read-only source-of-truth file (schema-current.md ## Required file-set → DICE.md).
# Present so the required-file-set check sees it and MIG-04's "read-only never touched"
# assertion has a concrete target. Migration NEVER mutates this file (SAFE-05).

| turn | roll | die | result | rng_cursor |
|---|---|---|---|---|
| T0000 | watch-vigilance | d20 | 14 | 0 |
