# Sub-agent runners — Recall, Bookkeeper, and Verifier

This file specifies how each of the three companion roles (Recall, Bookkeeper, Verifier) runs on
Claude Code and Codex, and what the Director does when no sub-agent or background process is
available. It does **not** duplicate the role/tier table or fg/bg map (those live in
[`async-save.md`](./async-save.md)), the Recall retrieval job spec (that lives in
[`recall-rag.md`](./recall-rag.md)), or the Verifier pre-show checklist (that lives in
[`integrity.md §9`](./integrity.md)).

---

## Runner table

| Role | Timing and blocking | Claude Code runner | Codex runner | Fallback (Director inline) |
|------|---------------------|--------------------|--------------|---------------------------|
| **Recall** | Stage 2. Director blocks — the scoped context packet must exist before stages 3, 4, and 5 can proceed. | Delegated sub-agent; Director awaits the completed packet before proceeding. | Delegated sub-agent or inline call; Director awaits the completed packet. | Director builds the scoped recall packet itself per `recall-rag.md` (three routes, RetrievalScope, tiered budget). Identical packet, no packet omitted. |
| **Bookkeeper** | Stages 6–9. Truly concurrent — overlaps the player reading the shown scene. | `run_in_background` task or a background sub-agent handed the new envelope and these rules. Bookkeeper may run a lighter model (its work is deterministic). Watches `games/<slug>/TURNS/` and writes `.bookkeeper/last_projected`. | Background terminal process or scheduled worker that watches `games/<slug>/TURNS/` and applies each envelope's ops, writing `.bookkeeper/last_projected` (and `.bookkeeper/error` on failure). | Director applies the turn envelope projection itself in the same response as the narration; never deferred (SKILL.md SAVE-02). Identical result; only the latency overlap is lost. Projection is never skipped. |
| **Verifier** | Stage 5 (pre-show). Director blocks — the pre-show check must pass before the scene is shown. The Verifier checks the **stage-4 locked outcome + assembled context packet**, not a committed turn file — at this point no turn file has been written yet; the turn envelope is written only after the scene is shown (stage 5). | Delegated sub-agent; Director awaits the result before showing the scene. | Delegated sub-agent or inline call; Director awaits the result. | Director runs the `integrity.md` §9 pre-show checklist itself. Identical check, never skipped. |

| **NPC actor** (crew) | Stage 3, after the outcome is locked. Director blocks on the batch; the agents run in parallel with each other. | One Agent/Task call per present NPC, all in ONE message (≤ 6). Light model OK. | Parallel sub-agents if available. | Director voices each NPC itself (Stage 3 one-at-a-time pass). |
| **World** (crew) | Stages 6–7. Truly concurrent — overlaps the player reading. Results applied at the next turn's Stage 0 (turn-loop CREW-04). | `run_in_background` sub-agent; returns change-request JSON, writes nothing. | Background sub-agent / task. | Director runs Stage 6–7 inline before the commit. |
| **Content fill** | On demand, foreground if the scene needs it now, else background. | Sub-agent per item (quest giver, merchant + wares, dungeon outline, room fill, codex entry, almanac events, home/animal proposal, ghost beat rewrite); several in parallel. | Same. | Director writes it inline. |

Full map (genesis, recall, maintenance, companions): SKILL.md §Sub-agent map.

---

## Blocking vs concurrent

Recall and Verifier are delegated sub-agents the Director **blocks on**: delegating to a lighter
model reduces the Director's context load, but the delegation does not make these roles concurrent
or off the critical path. Recall must finish before the actor and narration passes can read its
packet (stage 2 → stage 3 gate). Verifier must finish before the scene is shown (stage 5 pre-show
gate). Bookkeeper is the only role that is truly concurrent: it runs during stages 6–9 while the
player is reading, entirely off the critical path. For the fg/bg map and the verify-before-resolve
invariant that governs cross-turn ordering, see [`async-save.md`](./async-save.md).

---

## Fallback — no background runner available

When no sub-agent or background process is available, the Director performs each role's work
inline. The result is identical; only the latency advantage of delegation or concurrency is lost.
No role's work is ever skipped.

- **Recall (inline):** Director builds the scoped recall packet itself at stage 2 per
  `recall-rag.md` — same three routes (lexical, graph, episodic), same RetrievalScope and temporal
  filter, same tiered token budget. Identical packet.
- **Verifier (inline):** Director runs the `integrity.md` §9 pre-show checklist itself at stage 5
  — same checks (a–h), same bounded repair attempt, same fallback to locked outcome on failure.
  Identical check. Even inline, apply **GATE-0 — cite the row or it did not happen** (§9): every NPC
  line and every asserted canon detail must name its `KNOWLEDGE.md`/`STATE` row, or it is a leak /
  unestablished-canon STOP. When run as a delegated sub-agent on Claude Code, give it **fresh context**
  (it must not inherit the Director's dramatic impulse) and have it run the deterministic pre-pass —
  `node "${CLAUDE_SKILL_DIR}/engine/cli.mjs" validate <game_dir>` (structural invariants) and `… query … --holder
  <npc> --fact "<claim>"` (firewall lookup against the who-knows-what graph) — before the manual checks.
  Node absent (rare) → do GATE-0 by hand; never skip.
- **Bookkeeper (inline):** Director applies the turn envelope projection itself **in the same
  response as the narration** — same ops, same idempotency guarantee, same
  `.bookkeeper/last_projected` sentinel. There is no "after": the turn ends when the scene is
  shown, so a turn shown without its envelope written is a hard failure (SKILL.md SAVE-02),
  never a deferred save. Identical result; only the latency overlap with the player reading is lost. On resume in inline
  mode, re-derive projected status from the turn log (op-block presence) per `async-save.md` —
  do not assume the sentinel exists after a crash.

---

## Cross-references

- [`async-save.md`](./async-save.md) — four-role table, fg/bg map, verify-before-resolve
  invariant, envelope ops, Bookkeeper constraints
- [`recall-rag.md`](./recall-rag.md) — Recall's retrieval job spec (three routes, RetrievalScope,
  token budget tiers)
- [`integrity.md §9`](./integrity.md) — Verifier's pre-show checklist (checks a–h, bounded repair)
