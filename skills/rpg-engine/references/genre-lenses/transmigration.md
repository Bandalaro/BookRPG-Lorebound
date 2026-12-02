# Transmigration Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: transmigration` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The transmigration lens covers **"the hero who knows the story"**: transported or reborn *inside* a novel, game or drama they know, usually into a minor, villainous or doomed character. It leans on **`GM_SECRET.md ## Hidden facts`** (the canon plot, kept as a secret ledger the Director compares to reality), **`KNOWLEDGE.md` statuses** (what the hero remembers of canon is `known`, `suspected` or `false`), **story fronts** that are canon's scheduled events, and the **`RELATIONSHIPS.md` axes** (canon characters who do not know the hero, and whose canon relationships the hero is bending).

**How it differs from its siblings.** *Transmigration:* a **fictional story with a fixed plot** that the hero has read; foreknowledge is of plot beats and characters, and the story **resists** being changed. *Regression* ([`regression.md`](./regression.md)): the hero's **own life, earlier**; the timeline was lived, not read. *Reincarnation* ([`reincarnation.md`](./reincarnation.md)): a **new life**, memories of a past one, no plot to follow. *Isekai* ([`isekai.md`](./isekai.md)): an **unknown world**; the hero has no map. In transmigration the hero has the map, and the map is the problem.

---

## Pacing

Transmigration runs on **canon beat → deviation → butterfly → improvisation**:

1. **Arrival** — the hero wakes as the doomed character, checks what they remember, and works out where in the plot they are. The first scenes are a rapid orientation: how many days until the first death-flag?
2. **Flag avoidance** — canon's early events approach. The hero tries to dodge them: be nicer, leave early, befriend the protagonist. Each small change shifts something.
3. **Butterfly** — canon characters behave differently because the hero's presence changed their choices. The knowledge advantage erodes as the plot diverges, and canon's author-voice starts to push back.
4. **Off-script** — the hero is past the part they read; they must improvise in a world of familiar faces who are now real people.

Distribute the divergence: each major hero choice should either match canon (confirming memory) or break it (opening a new unknown).

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The canon ledger | `GM_SECRET.md ## Hidden facts` (class: gm-secret) and `## Arc objective` | Record canon beats as dated, secret entries ("Chapter 3: the heroine is poisoned at the banquet"). The Director compares each turn to canon to decide what is on-schedule, shifted, or dead. Never shown. |
| What the hero remembers | `state-files/world-and-belief.md` `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false` | Canon memory starts `known` but is only partial: the hero read the summary, not every footnote. A canon fact that proves wrong is downgraded to `false`. |
| Canon events as clocks | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `last_moved`) | A scheduled canon event (the banquet, the war, the heroine's awakening) is a front. The hero's changes slow, shift or mutate it; it may land in a different form. |
| Doomed-character fate | `CAMPAIGN.md ## Death profile` `mortality_mode`; `anti_loop_rules` | The villain's canon death is a front, not an inevitability; telegraph it, and let it be avoided by earned choices. Never an instant fate. |
| Canon characters as strangers | `RELATIONSHIPS.md` axes; `living-world.md` C2, C2c | The protagonist and love interests have canon relationships the hero is bending. Each begins with canon-shaped starting edges and then moves on real events; do not treat them as scripted. |
| Divergence is visible | `state-files/engine-ledgers.md` `## Story fronts` `tag`, `stage` | A `love` or `rivalry` front the hero disrupts can be re-tagged or re-staged (the convergence rule); keep the ladder honest. |
| Meta-awareness | `SKILL.md` rule 7; `integrity.md` | The hero's canon knowledge is `character-known`. Canon characters do not know the story; if the hero's foreknowledge is revealed, record who learned it. |

---

## NPC Emphasis

- **Canon characters are real people now.** The "cold duke" has a reason for his coldness the novel never explained. Reward the hero for treating them as people; punish treating them as scripted.
- **The protagonist is not a quest-giver.** If the hero befriends the canon protagonist, that person has their own wants and may be dismayed by being "handled". Per C0, they make moves.
- **The villain is someone's friend.** The doomed character has a household, servants, a family with a stake in their survival. These ties are the hero's first assets and first obligations.
- **Suspicious NPCs notice the change.** The hero acts out of character; someone close notices and the Director records it as a `suspected` belief, not a certainty.
- **Canon's "main cast" adjust.** If the hero removes a canon antagonist, someone else may fill the role. Plots seek their shape.

---

## Optional Presets

```
canon_pull: soft   # or: firm | none
```

- **`soft`** — the story drifts away from canon easily; the world is a setting more than a script.
- **`firm`** — canon resists: scheduled events find another route, and the hero must work to break them. Fronts re-seed after being stopped.
- **`none`** — canon is only a starting point; after the first few beats the world is the hero's.

A second preset is the source: `canon_form: novel | game | drama`. A *game* canon invites visible quest-chains and flags; a *novel* canon invites narration-voiced twists.

---

## Tropes to Embrace and to Avoid

**Embrace:** the first death-flag dodged, "that is not how the book went", the villainess who is warmer than written, the plot twist the hero did not read, the character who sees through them, the beloved canon hero who turns out to be a monster up close, a death scene the hero once skimmed now happening in front of them.

**Avoid:** an all-knowing hero, a canon that never resists, NPCs who exist only to react to meta-knowledge, and quoting "chapter numbers" in narration (the Director keeps the ledger; the hero remembers vaguely).

---

## Example: Soft Move vs. Hard Move

**Soft move (warning).** The hero skips the banquet that canon says ends with their character exiled. The Director shows the invitation resent, with the duke's seal, and a note: "Your absence has been remarked." The canon beat has shifted but not vanished; the `GM_SECRET.md` entry notes it as "pending, altered".

**Hard move (consequence).** The banquet is held without them; the protagonist, who in canon was poisoned there, is not poisoned — but someone else is, and the hero is blamed in absence. The `front:banquet` matures differently, `KNOWLEDGE.md` marks "protagonist poisoned" `false`, and the hero is now off-script. The move is committed and shown.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `cinematic` or `manga` | Meta-reactions and reversals read well in a stylised frame. |
| `scene_length` | `standard` | Room for a remembered beat to meet a changed present. |
| `content_rating` | `standard` | Match the source story's tone, at the source's full intensity. `mature-18` fits the dark-canon transmigration (the villainess executed, the extra who dies in chapter one, the grimdark novel no one should live in): canon's brutal death scenes as the hero's looming fate, a cruel cast who are crueller in person, torture and execution as scheduled beats, adult romance and seduction with canon's love interests written to the door (fades per `integrity.md §7`). |
| `tracks` | `{ canon: 6 }` | A visible measure of how far the story has drifted from the hero's memory. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **supernatural** (real powers and magic; scale x4: a district / a battlefield). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Arc objective`, `## Story fronts`.
- `state-files/world-and-belief.md` — `KNOWLEDGE.md` statuses, `RELATIONSHIPS.md`.
- `living-world.md` — C0 forward motion, C2c personality gating, C5 arc objective, C5b arc.
- `integrity.md` — knowledge firewall.
- Related lenses: [`isekai.md`](./isekai.md), [`regression.md`](./regression.md), [`reincarnation.md`](./reincarnation.md), [`romance.md`](./romance.md), [`fantasy.md`](./fantasy.md).
