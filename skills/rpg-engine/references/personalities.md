# Personality profiles — hero + NPCs

> Part B of the former world-and-characters.md (split Phase 18).

## PART B — Personality profiles (genre-adaptive, detailed)

Personality is **shown through dialogue and behavior**, never dumped as labels in player narration.
Store the structured profile; express it in play.

### Hero profile — append to `CHARACTER.md`
Derive ENTIRELY from the 25 answers + genre. Do NOT invent feelings the player never implied.
```markdown
## Personality
traits:                      # tendencies, 2-4 per axis (status.net framing; your words)
  interpersonal: [ guarded, loyal-to-few ]
  emotional: [ slow to anger, grief-driven ]
  intellectual/belief: [ skeptical of oaths, duty over glory ]
type_sketch:                 # MBTI-style AXES as tendencies, not a verdict (simplypsychology framing)
  social_orientation: introvert-leaning
  information: concrete/sensing-leaning
  decisions: principle/thinking-leaning
  structure: planning/judging-leaning
values: [ protect the border town, clear the family name ]
fears: [ becoming her father, the covenant's reach ]
drives: [ proof the seal is forged ]
voice: clipped, dry, speaks in facts not feelings
flaws/weaknesses: [ oath-bound: cannot knowingly lie to a covenant officer ]
```
**Hard rule:** during PLAY you never decide the protagonist's voluntary choices, in-the-moment
emotions, or beliefs — those are the player's. Enduring temperament from synthesis may color
narration of involuntary reactions only.

### Starting stat budget (P4 synthesis) — fixed 0–5 scale
Attributes and skills use the **0–5 scale** (see `resolution.md`). Distribute a starting budget so an
ordinary competent task lands near T10 (~55–80%):
- **Grounded start** (gritty/survival/mundane): attributes sum ~8 across 3–4 attrs; 2–3 key skills at
  rank 2–3; at most one ability at rank 1.
- **Heroic/cultivation/epic start**: attributes sum ~10–12; a signature skill at rank 4; one–two
  abilities at rank 1–2.
Keep it bounded and human-readable; growth comes from earned DP, not a bigger starting sheet.

### NPC profiles — `NPCS.md` (layered, per important actor)
Each important NPC acts from its OWN profile (director/actor separation): `ACTION =
policy(actor_state, perceived_world)`. NPCs are NOT omniscient and do NOT exist to counter the hero.
```markdown
# NPCS
## npc:duke-aldric  [T0000]
identity: Duke Aldric Varn, 54, lord of Greyhold, house:varn
pronouns: he/him                                 # she/her | he/him | they/them; the art reads it (never guess)
look: iron-grey beard, hawk nose, broad, fur-collared black coat, signet ring
faction: house:varn                              # member faction id, or none
temperament: [ stern, patient, pragmatic ]       # tendencies; stress amplifies, never replaces
type_sketch: { social: extravert, info: sensing, decision: thinking, structure: judging }
type: ESTJ                                       # one of the 16 (Cast diversity below); no two NPCs share one
values: [ the realm before the house, order ]    # UNIQUE per NPC — no two share the same core ideal
drives: [ hold the border till the spring levy ]  # ONE concrete want right now — a thing, not an abstraction
need: { material: low, safety: low, social: low }  # pressure tiers; non-baseline example: { material: high (lost the harvest), safety: low, social: med }
expression: formal address, long silences, tests people with small favors
tells: goes very still, then over-precise with his words  # optional — the physical leak under strong feeling (Emotion-Thesaurus, prose-craft.md D2.2)
suppresses_as: formal courtesy, clipped answers           # optional — how THIS NPC masks a feeling they are hiding (the mask the leak betrays)
speaks_about: [ the garrison's grain, his heir's marriage, the old war ] # concrete topics, not ideals
current_emotion: { trigger: border raids, feeling: cold worry, intensity: med } # transient
knowledge: see KNOWLEDGE.md rows owned by npc:duke-aldric
plan: secure the border before winter; marry his heir to house:renn
relationships: see RELATIONSHIPS.md (directed; A->B need not equal B->A)
```

**`need:` — three-axis pressure block.** Tiers are `low | med | high` across three axes: `material`
(food, money, shelter), `safety` (physical threat, stability), and `social` (belonging, status,
connection). This is the engine behind which social move an NPC makes — it feeds Stage 6 world-sim
and the desperation override (see PART C, Plan 14-02). Rules:

- Need changes **ONLY** via committed `[Tnnnn]`-keyed deltas in the turn envelope (same convention as
  the `RELATIONSHIPS.md` edge upsert — see `references/state-files.md`); never a hidden or re-simulated
  value.
- **Drift rule (deterministic — not a roll):** an unmet need (a tier stuck above `low` when the
  underlying cause is unresolved) drifts **up one tier every 4 advancing turns**; a met need (cause
  resolved) decays **down one tier every 8 advancing turns** toward baseline. "Advancing turn" is the
  §5 mode-gate definition (PLAY/CUTAWAY) — see `integrity.md §5`. Each drift delta is a committed op
  with `[Tnnnn]` provenance, fully replayable.
- Hero actions that **help** an NPC lower that NPC's relevant need tier; hero actions that **rob,
  threaten, or harm** an NPC raise the relevant tier — each as a committed delta. These are ordinary
  committed ops targeting the `need:` field, not special cases.
- Omit the cause note when the tier is at baseline (`low`); include it for any non-baseline tier,
  e.g. `material: high (lost the harvest)`.

Rules (enforced):
- Traits are tendencies — a competitive ally seeks a rematch, not automatic betrayal; admiration can
  coexist with insecurity; rivalry can mean effort, not hatred.
- Jealousy/anger has a named target and cause. Disagreement has a concrete interest behind it.
- Relationships are directed and multidimensional (six axes, `RELATIONSHIPS.md`). Type labels never
  establish romance or consent; the protagonist's feelings stay player-owned.
- Persisted personality change needs causal events, not drift. A recurring NPC keeps a recognizable
  voice across scenes and after resume.
- No forced ratio of friendly/hostile NPCs. A cruel court can stay cruel while its members differ in
  motive and method.
- **Distinct values (enforced — fixes the "everyone talks about the same thing" bug).** Each important
  NPC's `values`/`drives` must differ from the hero's AND from every other named NPC, rooted in their own
  station, faction, age, and genre role. The whole cast preaching one abstract ideal (everyone about
  "freedom", "control", "rank") is a bug. At P5b, give each NPC a **different core want**; keep a quick
  mental (or `INDEX.md`) tally so no two overlap.
- **Concrete concerns, not abstract ideals.** An NPC talks and acts from their own specific stakes — this
  harvest, their rank, their rival, their child, a debt, a grudge — pulled from their `drives` / `plan` /
  `speaks_about`, never a generic concept. Before you voice an NPC, read THAT NPC's `values`/`drives`/
  `speaks_about` row and speak from it; never default to the hero's motif or one house style. Repeated
  abstract-theme dialogue across the cast is the monotony bug.
- **On-demand creation (enforced).** The moment a new NPC first speaks or materially affects play, write
  their `NPCS.md` profile with the FULL block — `identity`, `temperament`, `type_sketch`, `type`, `values`,
  `drives`, `expression`, `speaks_about`, `plan` — distinct per the rules above, with `[Tnnnn]` provenance
  (the turn that introduced them). A nameless one-line walk-on can wait; anyone who recurs, is named, or
  takes an action gets the full structured block **before their second scene**. A recurring NPC saved as
  bare prose with no `values`/`drives`/`speaks_about` is a bug — that gap is what makes a new NPC drift
  into the hero's motif.

### Cast diversity (MUST — no monolithic or generic characters)
Every character differs by personality. The 16 Myers-Briggs types are the backbone; they are tendencies, never a cage.
- **Every named NPC carries `type: XXXX`** (one of the 16 below) on its card, beside `type_sketch`, `temperament`,
  `values`, `drives` and `expression`/`voice`. Pick the type that fits the NPC's station, history and role.
- **No two NPCs of one campaign share a type until all 16 are used**; after that, reuse the least-used type. Before you
  write a new card, check the types already on `NPCS.md` (`NPCS/`).
- **The apps enforce it.** When a card is committed with no valid `type` or with a type another NPC already holds, the
  code writes a free one (stable per NPC) as `type: ISFP (code T0012; ENFP taken)`. Play that type from then on; you
  may edit the card later with a reason, the code only steps in again if it is missing or taken.
- **Walk-ons too.** A nameless one-scene extra still gets one specific trait and one speech habit (the ferryman
  counts coins aloud; the guard ends every sentence with a question). Never a generic "gruff guard" voice.
- **A type is a tendency, not a cage.** Values, drives, arc, genre, mood and the moment still shape every line. Two NPCs
  with neighbouring types still differ by values, station and voice; stress bends a type, it never replaces the card.
- **The hero is the player's.** The hero may carry a `type_sketch` derived from the 25 answers; never assign the hero a
  type, never let the code or an NPC rule decide the hero's personality.

| type | talks | decides | under stress | blind spot |
|---|---|---|---|---|
| INTJ | few words, long-range plans | alone, by a cold model of the future | withdraws to scheme | other people's feelings as data |
| INTP | thinks aloud, hedges every claim | by logic, after questioning every premise | turns pedantic and remote | deadlines, follow-through |
| ENTJ | brisk orders, cuts small talk | fast, for the goal | bulldozes whoever stalls | who gets hurt on the way |
| ENTP | quips, plays devil's advocate | by arguing ideas until one survives | scatters into new schemes | finishing, other people's patience |
| INFJ | quiet, careful, reads the room | by private conviction | turns obsessive, then shuts the door | asking for help |
| INFP | soft, earnest, full of images | by what feels true to their values | sulks, or rebels outright | practical limits |
| ENFJ | warm, persuasive, rallies people | for the group, by consensus | guilt-trips, smothers | their own needs |
| ENFP | bright, rambling, eager | by the most exciting possibility | overpromises and scatters | the boring details |
| ISTJ | plain, exact, by the book | by precedent and duty | clings to the rules | a new way that works |
| ISFJ | polite, attentive, remembers details | to protect their own people | quietly martyrs themselves | saying no |
| ESTJ | blunt, organised, gives instructions | by order and the chain of command | gets rigid and loud | exceptions and feelings |
| ESFJ | chatty, courteous, status-aware | for harmony and approval | gossips, takes offence | unpopular truths |
| ISTP | terse, practical, hands busy | by what works right now | goes silent, then acts alone | explaining themselves |
| ISFP | gentle, few words, sensory | by personal taste and loyalty | bolts, or lashes out | planning ahead |
| ESTP | loud, bold, physical | acts first, thinks after | takes reckless risks | consequences |
| ESFP | playful, expressive, of the moment | for fun and company | dodges hard truths | the long game |

Genre tailors the fields: a wuxia sect elder gets cultivation realm + sect rank + master/disciple
bonds; a noble gets title, house loyalty, and marriage politics; a sci-fi officer gets rank, faction
doctrine, and clearance. Add genre fields when research justifies them; keep it human-readable.

### `## Arc` — internal transformation (ARC-01; REQUIRED for major NPCs)

Lateral personality (`values`/`drives`/`temperament`/`need`) says who an NPC *is right now*; the `## Arc`
block says who they are *becoming*. It is **REQUIRED for every MAJOR NPC** — deterministically, any NPC that
is the **actor or target of a `GM_SECRET.md` story front**, OR a named **love interest / rival / mentor /
antagonist**. A minor or one-scene walk-on never needs one (optional there). Author it at the latest the turn
the NPC crosses into major (becomes a front actor/target, or is named as one of those roles), with `[Tnnnn]`
provenance — a major NPC left with no `## Arc` is the **lazy-cast bug** (LIVE-08 flags it on resume →
patchwork). A steady, unchanging major NPC is not an exemption — give them `arc_type: flat` (they already
hold the Truth); a flat arc is cheap to author and still fills the block. The behavior is in
[`living-world.md`](./living-world.md) C5b; this is the card shape:

```markdown
## Arc  [T0000]
arc_type: negative-corruption   # positive_change | flat | negative-disillusion | negative-fall | negative-corruption
lie:   "power is the only thing that keeps you safe"   # the misbelief driving them
ghost: "his holding was burned when he was a boy and no one came"   # the wound under the lie
want:  secure the regency                              # external goal = this NPC's top `drives` entry
truth: "safety shared is safety kept"                  # the lesson (Weiland's "Need") — may go unlearned
stage: active                                          # setup | reactive | moment-of-truth | active | low-point | climax | resolved
```

Rules (enforced):
- **No `need:` collision.** The internal lesson is `truth`, never a second `need` — the `need:` block above
  stays the single Maslow-style pressure engine. `want` IS the NPC's top `drives` entry (one home per fact,
  don't duplicate the goal text); the Want↔Need tension is `drives`/`want` vs `truth`.
- **`arc_type` governs the ending shape.** A `positive_change` NPC learns `truth` and acts on it; a
  **`flat`** NPC already holds `truth` and uses it to pressure *others'* lies (the impact-character role — a
  steadfast mentor); a `negative-*` NPC rejects or is destroyed by `truth`. A **villain** is usually
  `negative-*` with a coherent `lie`/`ghost` — give them a real philosophy, and a **moral AND physical
  defeat** at the climax (they exchange words as well as blows), never a silent removal.
- **`stage` advances only on committed events**, never by turn count; it is the NPC's private mirror of the
  campaign `tension_curve`/`beat` (BEAT-01). Pressuring an NPC's `lie` is a Director craft move
  (living-world.md C5b), not a hard per-turn gate — the cast's arcs breathe at their own pace.

---

