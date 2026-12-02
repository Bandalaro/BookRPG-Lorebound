# AUDIT — the-hundredth-wish

Dev/maintenance log; player-safe; append-only. Patchwork repair records are not in-world facts.

| id | logged | severity | category | rule | what happened | detected | in-game fix | skill-fix idea | status |
|---|---|---|---|---|---|---|---|---|---|
| A0001 | 2026-11-07 | medium | maintenance:backlog | rpg-patchwork step 1/2 | 282 turns were unarchived and CHRONICLE had no completed Book summaries. | patchwork survey | Books 1–5 summarized and prepared for verified archive; active Book 6 retained | Add an explicit resume warning when loose turns exceed one completed Book | recorded |
| A0002 | 2026-11-07 | medium | projection-mismatch | rpg-sync step 6 | Validate reports legacy `lead-known`, `audience-known`, and `character-known/gm-secret boundary` classes in KNOWLEDGE.md that are outside the current validator enum. | engine validate | Preserved as log-supported knowledge classifications; no historical turn rewritten | Add a migration/normalization rule for legacy knowledge classes before sync | flagged |
| A0003 | 2026-11-07 | medium | provenance-gap | rpg-sync step 6 / file-ops §D | T0030 is present and complete in TURNS, but JOURNAL.md has no T0030 deed row. | first-occurrence ledger sweep | Used T0030 itself for Book 1 summary; no invented JOURNAL row added | Add a provenance-gap repair report that points to the intact turn and offers forward correction | flagged |
| A0004 | 2026-11-07 | medium | maintenance:thread-sprawl | rpg-patchwork step 3 | THREADS.md contained 79 open rows, above the hard cap of 20. | engine validate | Collapsed to 13 live open/advancing threads plus 13 resolved/merged historical rows; no owed payoff was silently dropped | Make patchwork emit a merge candidate table before collapsing logistics chains | recorded |
| A0005 | 2026-11-07 | medium | projection-mismatch | rpg-sync steps 2–3 | STATE rng_cursor was 180 while the active and archived dice ledgers contain 117 committed rows; CHARACTER.md still showed genesis-era values despite committed progression through T0282. | rpg-sync preflight | Re-projected cursor and character sheet from the committed log; no turn, resource, or outcome changed | Add a resume check that compares the dice-row count and character current-state fields before play | fixed |
| A0006 | 2026-11-07 | medium | canon-drift | rpg-sync step 6 | STATE used unregistered `loc:nella-room` for the current workshop scene while the campaign's canonical room record is `loc:room-309`. | rpg-sync cross-file check | Normalized STATE location references to `loc:room-309`; location and scene outcome are unchanged | Check STATE location IDs against WORLD/GAZETTEER during every resume | fixed |
| A0007 | 2026-11-07 | medium | projection-mismatch | rpg-sync step 6 / PRES-01 | STATE.present mixed the focused Room 309 scene with off-scene tower-exit and property actors, despite SCENES.md having no parallel live scene. | rpg-sync cross-file check | Restored the focused-scene roster to Rian and Nella only; no actor location, turn, or outcome was invented | Validate STATE.present against the focused scene before play resumes | fixed |
| A0008 | 2026-11-07 | medium | pacing-flatness | rpg-engine rule 13 / CAMPAIGN GM performance | Player flagged over-rational, repetitive boundary/independence dialogue and reward-stalling that made NPCs feel monolithic rather than human. | player feedback | Added explicit affect-first voice and earned-payoff direction to the campaign contract; no in-world history changed | Require a distinct emotional motive and a concrete payoff/consequence check before each live scene | fixed |
| A0009 | 2026-11-07 | medium | maintenance:backlog | rpg-patchwork steps 1–2 | Book 6 had reached a complete 50-turn block (T0251–T0300) while remaining on the hot path; the prior maintenance survey had recorded the backlog but had not yet completed this archive. | patchwork rerun | Fresh backup verified; Book 6 summary written and archive prepared before deletion; T0301–T0310 retained active | Make the patchwork command expose an idempotent completion receipt after archive verification | recorded |
| A0010 | 2026-11-07 | medium | missing-social-propagation | player feedback / CAMPAIGN social-consequence policy | Rian's smooth public clears had no modeled cast-reaction field: the original hero, heroines, friends, good rivals, bitter rivals, and villains were not assigned trigger-dependent means or likelihoods for noticing him. | player feedback plus original-cast review | Added a latent Rian-facing reaction map to RELATIONSHIPS.md and GM_SECRET.md, plus a campaign rule requiring motive, means, and a plausible trigger; no turn or current STATE outcome changed | Require each major public divergence to pass a motive–means–trigger check before the next live scene | fixed |
# A0011 — Committed prose was hidden behind receipts

| field | value |
|---|---|
| category | narration / turn-output |
| detected | T0316–T0317 were committed with scene prose, but the visible responses presented command/save receipts instead of the lived scene. This made the campaign appear stalled even though the files advanced. |
| repair | T0318 restores the visible play contract: full cinematic prose, a concrete world move into Tower 6, and a stop at the next player-owned decision. |
| status | fixed at T0318 |

# A0012 — Reward scale was too narrow

| field | value |
|---|---|
| category | progression / reward-famine |
| detected | Player identified that Wayline Conduction, Concordance Lattice, and the Paper Zoo tag were technically complex but too narrow or deferred to make major victories feel materially stronger. |
| repair | Added CAMPAIGN reward_scale_policy and reward_famine_repair: major clears now require an immediate usable capability, access, leverage, or material-security expansion; future mastery cannot be the first useful moment. |
| status | fixed as an authoring rule at T0328 |

| id | A0013 |
| category | reward design / player-bias correction |
| detected | The first Tower 6 substitution-rune amendment added unrequested focus costs, rating downgrades, expiry, setup taxes, and scene limits. That converted a requested reward into a rationed trial version. |
| repair | T0330 superseded those clauses. Skill Substitution and Skill Translation are now full, immediately usable rewards without invented taxes or downgrades. |
| status | corrected in the live ledger |

