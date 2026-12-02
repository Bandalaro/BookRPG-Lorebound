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
> **Show and preserve the scene.** `TURNS/<NNNN>.md` contains the mechanical ops and the exact shown
> prose in `## Narration`. Parsers apply ops only; prose never creates deltas. Persist both in this
> response, then deliver the full scene as the final reply in inline mode. A file link/receipt is not
> narration. Historical mechanical-only turns remain readable; do not fabricate their missing dialogue
> or edit past turns. Recover exact transcript excerpts in a separately cited replay artifact if needed.

## Stage-by-stage fg/bg map

| Stage | Role | fg/bg | Why |
|-------|------|-------|-----|
| 1 director | Director | fg | Creative beat choice; drives the turn |
| 2 context | Recall | fg helper | Packet must be ready before the actor/narration pass reads it |
| 3 actor | Director | fg | NPC voices are part of the shown scene |
| 4 resolution | Director | fg | Outcome must lock before prose (LOCK-BEFORE-PROSE) |
| 5 narration+verify | Director + Verifier | fg | The scene IS the visible reply; Verifier runs pre-show |
| 6 world-sim | Bookkeeper | bg | Deterministic projection, overlaps the player reading |
| 7 story-fronts | Bookkeeper | bg | Clock/thread transitions off the critical path |
| 8 memory | Bookkeeper | bg | Journal + salience rows, no player wait |
| 9 commit | Bookkeeper | bg | Envelope ops applied idempotently after the scene is shown |

fg = stages 1–5 ending in the shown scene; bg = stages 6–9 persisting while the player reads — see SKILL.md narrate-first.

Scene switch decision: made at stage 1 (Director forward beat). Scene-focus op locked at stage 4 (resolution). Cut header emitted at stage 5 (narration — first line of the switched-to scene). SCENES.md rows written at stage 9 (Bookkeeper).

> Source: four-role table above + `docs/GAME-ENGINE.md` lines 52–62.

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
   texture — `prose-craft.md` Part D) and **STOPs** before the next voluntary decision. The scene
   is the final chat message, never a commit receipt (SKILL.md r4).
4. **Director writes the turn record** — `## Envelope`/`## Resolution`/the apply-once op table/
   `## Close`, plus `## Narration` containing the shown scene. Ops are the load-bearing mechanical
   part — write them completely. Retaining prose supports exact replay and voice retrieval.

   > **Inline mode (no background Bookkeeper):** steps 3 and 4 happen in the SAME response —
   > there is no concurrent "after". Do the envelope + projection writes as tool calls, then make
   > the final visible message the scene. A turn that shows prose and ends with no envelope is a
   > hard failure (SKILL.md SAVE-02), not a deferred save.

5. **Bookkeeper (background, concurrent with step 3/4), ONE batched pass:** consume the ops → rewrite
   `STATE.md`, append derived rows with `[Tnnnn]`
   provenance, apply `thread` ops to `THREADS.md`, bump `save_revision`, run the pre-commit integrity
   checks (`integrity.md` §3). Minimize round-trips; don't re-read unchanged files. **If this turn's
   number crosses a 50 boundary** (T0049, T0099, …): append the Book summary to `CHRONICLE.md` + copy to
   `TURNS/book-NN/_SUMMARY.md`; carry open threads forward in `THREADS.md`; archive the block's turn files
   AND roll up derived rows (`JOURNAL`/`DICE`, `valid_to`-closed `WORLD`/`KNOWLEDGE`) into `TURNS/book-NN/`
   via **copy → verify count → delete**. On success, mark the turn **projected**
   (`.bookkeeper/last_projected`); on failure, write `.bookkeeper/error` and flag the Director.
6. → see **Verify-before-resolve invariant** below.

## Verify-before-resolve invariant

The Director MUST NOT resolve turn N+1 until turn N is projected (`.bookkeeper/last_projected`) **or**
the Director re-derives turn N's state from the turn log itself. Reading and narration MAY overlap the
save; **resolution MAY NOT race it.**

Distinct from the stage-5 Verifier pass (`integrity.md` §9), which checks the scene before it is
shown; this invariant governs cross-turn ordering.

**Inline-mode resume (no background Bookkeeper sentinel):** when the Director resumes after a crash
or session break with no `.bookkeeper/last_projected` to read, determine whether the last turn was
projected by **re-deriving state from the turn log**. Specifically:
- If the highest `TURNS/<NNNN>.md` contains a parseable `## Committed deltas` op-block AND the
  derived `STATE.md` reflects that turn's ops → the turn is projected.
- If the op-block is absent or `STATE.md` does not yet reflect it → the turn is not projected;
  apply the ops idempotently before resolving the next action.

No new `STATE.md` field is required — the **op-block presence is the signal**. (D-09)

## Model tier per role

The Director is the only creative / non-deterministic role on the critical path and requires a **strong
model**. Recall, Bookkeeper, and Verifier do bounded, deterministic work (retrieval, projection, a fixed
check), so a **lighter model** yields the same result — the engine uses per-workload model selection
(`docs/FEATURES-AND-RAG.md`, §2.8). Concrete model names in "Running the Bookkeeper" below are
per-environment examples only, not locked rules.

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
set   GM_SECRET.arc.tension_curve = rising | T0037
set   GM_SECRET.arc.last_transition_evidence = "forged seal exposed to house:renn — T0037" | T0037
scene-open  <id> label=<L> location=<loc> participants=<ids> local_day=<N> local_date=<str>
scene-set   <id> <field> = <value>
scene-focus <id>
scene-close <id>
```

- `set` overwrites a `STATE`/`CHARACTER`/`GM_SECRET` field. `add` appends a row to a table. `supersede` sets a
  fact's `valid_to`. `edge` upserts a directed relationship row (latest wins). `front` updates a clock.
  `thread` upserts a `THREADS.md` row by id (latest wins); `status=resolved` moves it to `## Resolved`.
  `scene-open` adds a new row to `SCENES.md` with `status=live`. `scene-set` updates a single field
  on an existing SCENES.md row (clock advance, participant change, status change). `scene-focus` is a
  compound op: sets `status=focused` on the target scene, `status=live` on the previously focused scene,
  and restores `STATE.scene` / `STATE.present` / `STATE.position` from the SCENES.md row (saving the
  departing scene's current STATE.position to its row first) — all three STATE fields change atomically.
  `scene-close` sets `status=closed`; participants return to a single-scene state. All scene ops are
  idempotent (keyed by `[Tnnnn]`).
- The human-readable resolution + narration stay in the same file; these ops are the slice the
  Bookkeeper applies. **Ops are idempotent** — keyed by `[Tnnnn]`, applying the same envelope twice
  must not double-count.
  - **Composite dedup key for `add` ops (crash-replay):** For `add KNOWLEDGE` rows, the dedup key is
    `[Tnnnn]` + holder + fact substance identity (first ~40 chars of the fact text as a stable
    identifier) — a replayed `add` with the same turn id, same holder, and same fact is a no-op (the
    row already exists). For `add`/`edge` rows in RELATIONSHIPS, the dedup key is `[Tnnnn]` + source +
    target + relationship kind (same as the `edge` latest-wins upsert key). This catches semantic
    duplicates on crash-replay, not only byte-identical row strings. **No new op-format field is
    introduced; stays within the save-format fence.** The key is composed from existing row columns.

## Arc field operations

The Director's arc decisions follow the same apply-once pattern as all other ops. The fields targeted are the five in `GM_SECRET.md §Arc objective` (see `living-world.md C5`):

- `GM_SECRET.arc.dramatic_question` — the campaign through-line (rarely changes; only when the hero's choices make the original question genuinely unreachable)
- `GM_SECRET.arc.current_arc_objective` — the nearer dramatic target; replaced on completion or re-aiming
- `GM_SECRET.arc.tension_curve` — position on `setup → rising → turn → climax → resolution`
- `GM_SECRET.arc.arc_since` — turn ID when the current objective was last set or re-aimed
- `GM_SECRET.arc.last_transition_evidence` — brief phrase + turn ID of the committed event that justified the current `tension_curve` value

**Stage timing.** The Director proposes arc updates at stage 1 (Director-only reasoning; nothing enters the Recall packet or actor pass). Those proposals are locked with the rest of the turn's deltas at stage 4 and written into the turn envelope as `set GM_SECRET.arc.*` ops. The Bookkeeper applies them at stage 9 — pure projection of the Director's locked decisions, never invention of a new objective or transition.

**No double-advance.** Arc ops are keyed by `[Tnnnn]` like every other op. If the Bookkeeper replays an envelope (recovery path), it `set`-overwrites the same field to the same value — the arc does not advance a second time. A `set` on a `GM_SECRET.arc.*` field always overwrites; it never accumulates.

**Bookkeeper constraint.** The Bookkeeper projects the Director's locked arc ops verbatim. It must not invent a new `current_arc_objective`, advance `tension_curve` on its own judgment, or alter `last_transition_evidence`. Arc authorship belongs to the Director; projection belongs to the Bookkeeper.

## Running the Bookkeeper (environment-specific)

→ For runner mechanics across all three roles (Recall, Bookkeeper, Verifier) on Claude Code, Codex,
and the inline fallback, see [`subagents.md`](./subagents.md).

## Recovery & invariants (guarantees unchanged)

- **The turn log wins.** If projections lag or a crash hits mid-save, re-derive `STATE.md` + derived
  files from the turn log — glob **both** `TURNS/` and archived `TURNS/book-*/` (highest envelope), set
  `integrity: unverified`, reconcile, tell the player. Archiving never loses a turn; it only moves it.
- **Idempotent projection.** Never double-apply an envelope; keyed by `[Tnnnn]`.
- **Bookkeeper validates, never invents.** It runs `integrity.md` §3 before marking a turn projected; a
  failed check is a bug → it stops and flags the Director, which writes a corrective turn. The
  Bookkeeper must not "repair" by inventing or altering an outcome.
- `/sync` forces the Bookkeeper to flush and confirm. Resume (P8) always rebuilds from the log first.
