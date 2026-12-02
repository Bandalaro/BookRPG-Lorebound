# GM execution — evidence before assurances

Load with the turn loop on invocation, resume, compaction, and after a player reports flatness,
passive NPCs, reward famine, or missing scenes. This is the operational check for existing rules,
not a new resolution system. Apply in every genre; examples are not campaign canon.

Also apply [`genre-fidelity.md`](./genre-fidelity.md): preserve the requested activity mix through
setup and live play. A structural pass or an emotional NPC scene cannot compensate for replacing
the campaign's combat/mystery/romance premise with another activity. Preflight now includes genre review.

## 1. Execute, inspect, respond

Before planning each advancing turn, run:

`node "<resolved rpg-engine skill directory>/engine/cli.mjs" preflight "<game_dir>" --json`

Resolve the actual installed skill directory; `${CLAUDE_SKILL_DIR}` is not guaranteed on Codex.
Inspect the result, not just the exit code. `blocked` requires reconciliation before play.
Exit 0 means structural checks passed, **not** that the world is alive or the reward is adequate.
`review-required` requires the scene/payoff review below. `insufficient` means UNKNOWN: use the
relevant ledger and recent scene evidence to complete that check manually. Never invent tags for
old turns or treat missing evidence as proof that no event happened. A heuristic world-life alarm
does not require a wedding, death, humiliation, or hostile encounter on a timer.

Keep an internal, concise receipt in the NEW turn's `## Close`:

```text
preflight_basis: T0036; node preflight; structural pass; npc-initiative reviewed
gm_move: npc:friend arrives with her broken prototype and asks for help; knowledge/contact channel cited
npc_initiative: npc:friend
payoff_check: none due
stop_before: hero chooses whether to help
```

`npc_initiative` is a comma-separated list of NPC ids who actually initiated an action from their
own goal, or `none`. A mention, affection update, latent rival map, or reply to the hero's request
does not qualify. Record the action and provenance in the normal committed deltas too. A truthful
`none` is better than invented initiative. This tag is forward-only metadata; old saves remain readable.
`preflight_basis` records execution and dispositions, not hidden reasoning or a copy of secret facts.

If Node cannot execute, perform the same checks from files and record `manual` plus the actual
runtime failure and evidence inspected. Silent fallback means keeping plumbing out of the story;
it never means skipping work. An invalid knowledge class is a validation failure, not a runtime
failure. Do not proceed by calling it 'legacy'. If evidence cannot resolve it, report the specific
blocker OOC; never relabel an unknown fact as public merely to make validation pass.

## 2. Agency is ownership of the hero, not immunity from other people

The GM owns NPC action. A friend may visit, need help, celebrate, interrupt, sulk, or bring a personal
problem. A rival may mock, envy, confront, compete fairly, or play dirty. A villain may lie, exploit,
manipulate, or remain unapologetically cruel. Characters may swear when their voice and rating fit.
They need not announce that they respect choice or agree with the narrator's morals.

Choose actor → private want → present emotion → concrete action using their profile, history,
knowledge channel, means, and opportunity. The private motive stays private. Show behavior and
dialogue. Do not give the entire cast the same independence/contract/therapy vocabulary, and do not
give every woman the same defensive response. Quiet, affectionate, compassionate, petty, bitter,
irrational, cunning, and evil characters all belong when supported by the setting.

**Initiate before stopping.** Show the NPC's meaningful move, then stop before the hero must choose
or react voluntarily. Never author the hero's feelings, assent, forgiveness, or acceptance. Ordinary
contact does not require a prior invitation unless canon establishes one. Resolve any uncertain
hostile consequence through the established rules; do not guarantee humiliation or harm to fill a quota.
Do not teleport absent NPCs: establish travel/arrival or an existing message channel first.

**Continue through NPC-owned decisions.** 'Let her handle the intake; I stay silent' authorizes a
scene where she answers questions and the meeting produces an outcome. It does not authorize her
to bind the hero. A question directed at her is not a player stop. For 'continue/skip ahead', carry
out authorized routine steps and land at the next consequential hero decision. A pending caption
or other optional detail can remain pending while unrelated events proceed; do not hold the world
hostage or silently choose the answer. Settled decisions do not reopen without new evidence.

**Consequences must happen, not just be listed.** When a success changes someone's interests, select
a plausible reaction using motive, means, knowledge, opportunity, and elapsed time. Enact it when
due. A latent relationship map is preparation, not an event. 'Independent' is affiliation, not social
isolation; 'no unnecessary drama' does not switch off friendship, resentment, ambition, or initiative.
Do not make every victory provoke hostility. Ordinary warmth and uneventful travel remain valid.

## 3. Earned payoff must be usable and proportionate

Before locking a significant reward, compare achievement/effort/novelty with the established reward
scale and prior awards. State in plain language **what the hero can do or obtain now that they could
not before**, plus a practical example. A trophy, component, title, or promise may supplement a major
payoff; do not repeatedly substitute them for capability, access, resources, or relationship progress.
DP or the word 'reward' resetting a counter does not establish that the payoff fits the achievement.

For every cost, downgrade, duration, setup requirement, certification lock, or mastery deferral,
cite the pre-existing mechanic or explicit player agreement. Do not add restrictions after success
because a useful ability might change future challenges. Preserve real established limits and lock
legitimate new reward mechanics openly before acquisition; do not secretly nerf a granted reward.
Future mastery can expand a worthwhile baseline, not postpone its entire value. A player-approved
rule/reward change must preserve their requested scope; if it conflicts with locked canon, identify
the specific conflict OOC instead of silently shrinking the request.

When correcting underpayment, repair the documented earned shortfall at the next authorized
corrective commit, citing the old turn. Do not defer the owed repair to 'the next qualifying victory',
invent another quest, or rewrite history. Requested spending remains the player's choice: paying a
loan with prize money is not a GM penalty. Failures can still fail; these rules do not grant automatic wins.

## 4. Review the actual draft, then deliver it

- Can a reader identify different wants and emotions without the narrator explaining them?
- Did an NPC actually initiate when warranted, rather than receive another dossier entry?
- Does each boundary/permission/non-ownership aside have a scene-specific purpose? Remove boilerplate
  such as 'it has not become yours' after petting an animal. Show the animal's behavior instead.
- Did the authorized scene resolve, or did it stop at another NPC's question or a redundant micro-choice?
- Is the payoff usable now, with sourced limits and a clear connection to the achievement?
- Is the final PLAY reply the full lived scene, in the requested length, rather than a receipt,
  apology, list of planned improvements, or pointer to prose hidden in a file?

These are semantic checks; Node cannot certify emotion, reward fairness, or good prose. Repair the
draft while preserving locked outcomes. On a repeated complaint, inspect the failed scene and a
successful earlier scene directly; compare concrete differences. Save the correction AND demonstrate
it in the next authorized scene. An OOC explanation alone advances no time. Do not promise that an
'ironclad' note will guarantee future compliance.
