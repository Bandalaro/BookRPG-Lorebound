# Async save — four roles across the nine-stage loop

**Why:** generation is not the bottleneck; **waiting for file writes is.** The nine-stage loop splits
across four roles so the save happens *while the player is reading* instead of blocking the next action.

## Four roles (mapped to the nine stages)

| Role | Stages | Runs | Owns | Never does |
|---|---|---|---|---|
| **Director** | fg 1, 3, 4, 5 (decide → resolve → narrate → show) | foreground — the model the player talks to (**strong model**) | the forward beat, actor voices, resolution + locked deltas, the narration, and the single durable write per turn (the turn envelope); then STOP on the shown scene | touch projection files directly (only the envelope); wait on the full save before narrating; invent state the Bookkeeper hasn't confirmed |
| **Recall** | 2 (context packet) | fg helper (may be a **lighter model**; deterministic retrieval) | build the scoped, token-bounded packet per `recall-rag.md` (three routes, RetrievalScope + temporal filter, tiered budget); hand it up as the ONLY state the actor/narration pass reads | author, resolve, or leak `gm-secret` into the packet |
| **Bookkeeper** | bg 6, 7, 8, 9 (world-sim → story-fronts → memory → commit) | background — worker process or sub-agent (may be a **lighter model**; deterministic) | project the envelope into `STATE.md` + derived files; advance matured fronts/threads; append `JOURNAL` + episodic rows and the 20-turn digest; roll completed 50-turn Books into `CHRONICLE.md` + `TURNS/book-NN/`; validate invariants | invent, alter, re-resolve, or "fix" any outcome; change a Director decision; narrate |
| **Verifier** | 5 (pre-show check) | fg, inside stage 5 (may be a **lighter model**) | the pre-show pass per `integrity.md` §9 — agency, PROTECTED_CANARY / no `gm-secret` leak, provenance, rating, state hygiene, and the arc/anti-stagnation check — one bounded repair, else fall back to the locked outcome | change the locked outcome; author new story; replace the §3 pre-commit checks (those still run at commit, stage 9) |

**Only the Bookkeeper writes projection files.** The Director's single authoritative write per turn is
the compact **turn envelope**.

> **Narrate-first (latency + visibility).** Lock the outcome in reasoning → **SHOW the scene as the reply**
> → then persist (mechanical envelope + projection) in one batched pass. The player waits only for the
> scene; all file work happens after. Don't rewrite large files or re-read unchanged ones; recall uses the
> in-session cache (SKILL.md step 6), so a routine turn touches disk ~once (the envelope + batched ops).
>
> **The scene is the chat, the file is mechanical-only.** `TURNS/<NNNN>.md` never contains narration prose
> — it holds the ops. The two failure modes this prevents: (a) "scene shown, no file saved" → every turn
> still ends with its envelope persisted; (b) "file saved, scene hidden as a receipt" → prose has no file
> slot, so it MUST be the visible reply (SKILL.md rule 4 FINAL-MESSAGE gate). Both are hard-rule failures.

## The key idea: the envelope is truth, state files are projections

`TURNS/<NNNN>.md` is the durable source of truth (hard rule 3). `STATE.md`, `WORLD.md`, `KNOWLEDGE.md`,
`RELATIONSHIPS.md`, `JOURNAL.md`, `NPCS.md` are **projections** of the turn log — always re-derivable.
So the Director durably writes only the small envelope on the critical path; the larger projection work
moves off it, into the Bookkeeper. That is the entire latency win.

## Turn flow (replaces the blocking "record" step)

1. **Bookkeeper → Director (pre-turn):** hand the Director the bounded recall slice for this scene
   (present entities, last ~8 turns, top-salience memories, anything the player named), filtered by
   knowledge class (`integrity.md` §2): never `gm-secret` into narration; `actor-known` only to the
   NPC that owns it.
2. **Director resolves:** lock every roll + delta; run the self-check (agency, no leak, provenance,
   rating).
3. **Director narrates the scene AS THE VISIBLE REPLY** (outcome already locked in step 2; manga/manhwa
   texture — `world-and-characters.md` Part D) and **STOPs** before the next voluntary decision. The scene
   is the chat message, NOT a file; the final message is the prose, never a commit receipt (SKILL.md r4).
4. **Director writes the MECHANICAL-ONLY envelope** of `TURNS/<NNNN>.md` after the scene — `## Envelope`/
   `## Resolution`/the apply-once op table/`## Close`, **no prose** (it is already in the chat). Ops are
   the load-bearing part — write them completely.
5. **Bookkeeper (background, concurrent with step 3/4), ONE batched pass:** consume the ops → rewrite
   `STATE.md`, append derived rows with `[Tnnnn]`
   provenance, apply `thread` ops to `THREADS.md`, bump `save_revision`, run the pre-commit integrity
   checks (`integrity.md` §3). Minimize round-trips; don't re-read unchanged files. **If this turn's
   number crosses a 50 boundary** (T0049, T0099, …): append the Book summary to `CHRONICLE.md` + copy to
   `TURNS/book-NN/_SUMMARY.md`; carry open threads forward in `THREADS.md`; archive the block's turn files
   AND roll up derived rows (`JOURNAL`/`DICE`, `valid_to`-closed `WORLD`/`KNOWLEDGE`) into `TURNS/book-NN/`
   via **copy → verify count → delete**. On success, mark the turn **projected**
   (`.bookkeeper/last_projected`); on failure, write `.bookkeeper/error` and flag the Director.
6. **Verify-before-resolve gate:** the Director MUST NOT *resolve* the next action until the Bookkeeper
   confirms the previous turn is projected — **or** the Director re-derives current state from the turn
   log itself. Reading and narration may overlap the save; **resolution may not race it.**

## Compact turn record (inside `TURNS/<NNNN>.md` — machine-appliable)

Write the "Committed deltas" as explicit, apply-once operations so the Bookkeeper projects
deterministically (no prose parsing). One op per line:

```
set   STATE.save_revision = 37
set   STATE.world_date = "Year 742, Spring 2, 09:10"
set   STATE.absolute_day = 1802
set   STATE.tracks.mana = 3
add   WORLD.facts   | player-visible | <fact text> | valid_from=T0037 | T0037
supersede WORLD.facts | <old fact> | valid_to=T0037
add   KNOWLEDGE     | npc:rival-lord | suspected | <content> | <source> | actor-known | T0037
edge  RELATIONSHIPS | npc:rival-lord -> @protagonist | rivalry=0.5 | T0037
add   JOURNAL       | T0037 | <world_date> | 0.6 | player-visible | <deed>
front GM_SECRET     | front:succession | 1/6 | T0037
thread THREADS      | thread:forged-seal | advancing | owed=<what still has to happen> | T0037
```

- `set` overwrites a `STATE`/`CHARACTER` field. `add` appends a row to a table. `supersede` sets a
  fact's `valid_to`. `edge` upserts a directed relationship row (latest wins). `front` updates a clock.
  `thread` upserts a `THREADS.md` row by id (latest wins); `status=resolved` moves it to `## Resolved`.
- The human-readable resolution + narration stay in the same file; these ops are the slice the
  Bookkeeper applies. **Ops are idempotent** — keyed by `[Tnnnn]`, applying the same envelope twice
  must not double-count.

## Running the Bookkeeper (environment-specific)

- **Codex:** start a background process that watches `games/<slug>/TURNS/` and applies each new
  envelope's ops to the projection files, writing `.bookkeeper/last_projected` (and `.bookkeeper/error`
  on failure). Use Codex's background terminal process or a scheduled worker.
- **Claude Code:** run the projector as a background task (`run_in_background`) watching the same
  directory, **or** delegate each turn's projection to a background sub-agent handed the new envelope +
  these rules. Keep the Director on Opus; the Bookkeeper may run a lighter model (its work is
  deterministic).
- **No background available (fallback):** the Director still writes only the small envelope on the
  critical path, then applies the projection itself right after narrating. Identical result, just not
  overlapped — correctness is unchanged, only the latency win is lost. Never skip the projection.

## Recovery & invariants (guarantees unchanged)

- **The turn log wins.** If projections lag or a crash hits mid-save, re-derive `STATE.md` + derived
  files from the turn log — glob **both** `TURNS/` and archived `TURNS/book-*/` (highest envelope), set
  `integrity: unverified`, reconcile, tell the player. Archiving never loses a turn; it only moves it.
- **Idempotent projection.** Never double-apply an envelope; keyed by `[Tnnnn]`.
- **Bookkeeper validates, never invents.** It runs `integrity.md` §3 before marking a turn projected; a
  failed check is a bug → it stops and flags the Director, which writes a corrective turn. The
  Bookkeeper must not "repair" by inventing or altering an outcome.
- `/sync` forces the Bookkeeper to flush and confirm. Resume (P8) always rebuilds from the log first.
