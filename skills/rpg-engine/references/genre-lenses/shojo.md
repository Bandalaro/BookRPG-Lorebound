# Shojo Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: shojo` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The shojo lens tunes Director emphasis for campaigns where emotional interiority, personal identity, 
and intimate relationships are the primary plot engine. It leans on five core hooks: **affection 
axis** (concentrated, high-movement), **D2 interiority** (internal monologue, sensory emotion), 
**D3 pacing** (emotional beats held), **KNOWLEDGE suspected status** (beliefs the hero holds about 
others that may be wrong), and **prose tension_curve** mapping to emotional beats (not external 
conflict). Romantic development is common but not required; identity and belonging anchor the genre. 
No new dice, no new state, no core-loop change.

---

## Pacing

Shojo does not follow external plot. The Director maps turns to **emotional journey alongside 
fiction**, tracking emotional arc as closely as event arc. The five-beat rhythm:

1. **Self-uncertainty** — the hero begins uncertain about their own wants, identity, or worth. An 
   early scene establishes what the hero believes about themselves (often limiting or false). Show 
   this through their internal voice and the habits born from it. Stage 5 narration (D2 interiority: 
   internal monologue or close third showing doubt).

2. **Vulnerability trigger** — circumstances force the hero to *acknowledge* a feeling they have 
   been suppressing: attraction, loneliness, ambition, fear of inadequacy, desire for acceptance. 
   Not a confession yet—an internal recognition only. The hero notices something about themselves 
   they cannot unsee. Stage 5 (D2: emotion shown through body and sensation, not labeled).

3. **Connection gesture** — the hero names the feeling to another person, or acts on it in a small 
   way. This is not a major declaration; it is armor dropped enough to let someone in. A conversation 
   where they admit fear. A moment where they let their guard down. The other person's response 
   matters enormously (their affection move may shift per the revelation). Stage 5 (D4a intimate 
   voice) + Stage 6 (NPC response gated by their affection axis and values).

4. **Integration** — the hero's self-understanding shifts. They did not become a different person; 
   they integrated a part of themselves they had rejected or hidden. A scene where they make a choice 
   from their new understanding, not their old fear. Stage 5 (D2: sensory texture of the new 
   baseline, how they move differently) + Stage 6 (the world responds to the changed person).

5. **Resonance** — the change echoes outward. An NPC who sees them differently now. A relationship 
   that deepens because the hero stopped hiding. A future that opens up because they are no longer 
   locked in their old pattern. This is not a climax; it is the quiet consequence of the hero 
   becoming more whole.

**Key discipline:** Interior feeling *is* plot. Do not subordinate emotional beats to external 
action. A scene where the hero sits alone and realizes they are worth something is as crucial as 
a scene where they overcome an external obstacle. Use D2 interiority (D2.1 sensory richness: the 
specific pressure of emotion in the body, not the label). Use D3 pacing to hold these moments: 
do not rush. Do not explain.

---

## Engine Hooks

Shojo tunes these specific mechanics to center emotional experience:

| Hook | Tuning |
|------|--------|
| **affection axis** (`RELATIONSHIPS.md`) | High movement, tightly tracked. Each significant NPC's affection shifts visibly (0.15/event cap still applies; movements are earned, not instant). Primary relationships show emotional responsiveness: an NPC's affection rises when the hero shows vulnerability; it falls if the hero withdraws or uses them. Affection arc is *the* relationship arc; track it carefully. |
| **D2 interiority** (`prose-craft.md D2`) | Mandatory. Internal monologue or close-third showing the hero's emotional state, doubt, realization, fear. Emotion is shown through sensation and body (D2.1 sensory richness): the tightness in the chest, the flutter, the weight. Not labeled ("she was nervous"); rendered ("her hands would not stop shaking"). NPC interiority also shows via behavior and D2 sensory detail. |
| **D3 pacing** (`prose-craft.md D3`) | Emotional beats are held. Do not compress a realization into one flat sentence. An emotional turn deserves the same narrative craft an action scene receives. A D1 panel (establishing moment → the feeling lands → reaction → held image) carries emotional weight as much as physical impact. Vary sentence rhythm (D2.1) to mirror feeling. |
| **D4a intimate voice** (`prose-craft.md D4a`) | When dialogue carries emotional weight (confession, vulnerability, a moment of being seen), use intimate voice. Close, specific, stripped of pretense. Not every line is intimate; reserve it for beats where armor drops. |
| **KNOWLEDGE suspected status** (`state-files/world-and-belief.md KNOWLEDGE.md`) | Shojo campaigns track what the hero *believes* about others (status: `suspected`) separately from truth (status: `known`, `gm-secret`). The hero may believe an NPC does not care about them (suspected: false belief). That belief shapes their behavior. When the truth is revealed (the NPC *does* care), the hero's emotional understanding shifts. Use this for emotional irony: the hero's fear is unfounded; the NPC they thought did not notice them has been paying attention all along. Map `believed` emotional beliefs in KNOWLEDGE rows and upgrade status when the hero learns truth. |
| **tension_curve to emotional beats** (`GM_SECRET.md` arc) | Map story-arc stages to emotional beats, not external plot. Setup = hero's self-uncertainty. Rising = vulnerability trigger. Turn = connection moment. Climax = integration choice. Resolution = resonance. The "tension" is emotional, not external. A quiet scene where the hero decides to be honest with someone is the climax, not the denouement. |

---

## NPC Emphasis

Shojo NPCs are partners in emotional discovery. The lens reinforces C2 relationship development and 
C2a affectionate-touch craft:

- **Every significant NPC reflects something back to the hero.** A confidant NPC helps the hero 
  articulate what they feel (they become a mirror). A rival NPC shows the hero a version of 
  themselves to resist or admire (they are a counterpoint). A love-interest NPC accepts the hero's 
  vulnerability and does not minimize it (they are a sanctuary). Reload each NPC's relationship to 
  the hero before scenes; show how they see the hero and what that seeing means.

- **NPCs have their own emotional arcs.** A shojo campaign is not *about* the protagonist alone. 
  Support NPCs should show growth, struggle, or self-discovery of their own. When an NPC speaks about 
  their own fears or wants (C2c `drives`), the hero (and player) sees them as fully human. An NPC who 
  only exists to support the hero's journey is shallow; an NPC with their own emotional stakes becomes 
  a peer in the campaign.

- **Dialogue prioritizes feeling over exposition.** NPC speech should express emotion first. 
  Information can come later (or not at all). A character who speaks to *deliver information* is a 
  tool, not a person. A character who speaks to *express themselves* is alive. Reload each NPC's 
  `current_emotion` before scenes where they speak. A character who suddenly sounds different 
  (less vulnerable, more hostile, tone-deaf to the hero's feelings) breaks the lens and must be 
  explained by a Stage 6 emotional shift.

- **Affection is visible in small acts.** C2a affectionate-touch craft applies fully. An NPC who 
  cares about the hero shows it through specific, consistent gestures: how they listen, the way their 
  eyes track the hero when they think no one is watching, small acts of consideration. These gestures 
  should be consistent (tied to the NPC's `temperament` and `values`) and should escalate with 
  affection growth. A NPC at affection 0.3 may offer advice; at affection 0.6, they may hold the 
  hero's hand during a confession.

---

## Optional Presets

Add to `CAMPAIGN.md`:

```
emotional_focus: growth           # or: romance | identity | belonging
```

- **`growth`** — The hero learns to value themselves. The campaign tracks self-acceptance and 
  confidence. Emotional beats center on the hero's realization of their own worth. Romance may be 
  present but is secondary to the hero's internal arc. Maps to `narration_style: literary` (D2 close 
  interiority).

- **`romance`** — Emotional connection centers on attraction and bonding with a specific person. The 
  relationship is the primary emotional thread (cross-ref `romance.md` for pacing, romantic-interest 
  NPC emphasis). Affection with one NPC is the high-stakes axis. Shojo + Romance creates the 
  traditional shape: proximity → obstacle → vulnerable moment → declaration (or action). Maps to 
  `narration_style: manga` or `literary` (D2.1 emotional sensory detail).

- **`identity`** — The hero discovers who they are or wants to be. The campaign explores gender, 
  sexuality, family role, or social standing. Connection happens through being *seen and accepted 
  for truth*. Shojo + Identity: the hero's self-uncertainty is rooted in not knowing who they are; 
  the campaign is the discovery. Maps to `narration_style: literary` (close interiority, D2.1 
  sensory emotion).

- **`belonging`** — The hero finds or builds a community that accepts them. Emotional beats center on 
  acceptance, trust, and chosen family. Multiple affection arcs, no single romantic focus. The hero 
  goes from isolated to integrated. Maps to `narration_style: cinematic` or `manga` (ensemble 
  interiority shifts, ensemble affection tracking).

**Rating ceiling.** Shojo often has a teen cast; the rating line follows the cast's age.
- **Teen cast (under 18)** — romance never goes past `standard`: blushing tension, a confession 
  on the rooftop, a first kiss. Nothing sensual, ever. Darkness may still run deep at 
  `mature-18`: brutal bullying, a cursed family's cruelty (the Fruits Basket register), grief, 
  self-harm as aftermath (never method), an abusive parent shown through its effects.
- **Adult cast (18+: university, workplace, court or fantasy-noble shojo)** — at `mature-18` the 
  romance runs at full adult heat: a possessive prince, a contract marriage turning real, 
  seduction and implied nudity written to the bedroom door, faded per `integrity.md §7`, and the 
  morning after held at full interiority; plus jealousy, betrayal and heartbreak that cuts.

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | literary or manga | Literary (close interiority, D2 sensory emotion) suits internal discovery and emotional beats. Manga (panel framing for emotional beats, D1 emotional punctuation) suits visual emotional expression. Both center the emotional arc, not external action. |
| `scene_length` | standard or cinematic | Emotional beats breathe. Auto-escalate to cinematic on vulnerability moments, confessions, integration scenes. Never brief; shojo needs space for interiority and dialogue subtext (D4a intimate voice). |
| `content_rating` | `standard` (teen cast) or `mature-18` (adult cast, or dark themes) | Teen romance caps at kissing; adult-cast `mature-18` = full adult desire up to the fade and heartbreak with teeth (see Rating ceiling). Sexual content fades per `integrity.md §7`. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- **C2** (`living-world.md C2`) — relationships develop believably at 0.15/event cap. Shojo campaigns 
  depend on relationship tracking.
- **C2a** (`living-world.md C2a`) — affectionate-touch craft. Hands held, embraces after confession, 
  the specific pressure of someone close. Narrate at full craft; these beats are as important as any 
  other story moment.
- **D0–D4a** (`prose-craft.md`) — D2 interiority (sensory emotion), D3 pacing (hold beats), D4a 
  intimate voice (vulnerability dialogue) are mandatory in shojo campaigns.
- **KNOWLEDGE.md** (`state-files/world-and-belief.md KNOWLEDGE.md`) — track suspected emotional 
  beliefs. The hero's fear that an NPC does not care, versus the truth that they do. Emotional irony 
  lives here.
- **`romance.md`** — if emotional_focus includes romance, reference for arc pacing and romantic-NPC 
  emphasis. Do not duplicate; shojo reinforces and deepens romance.md guidance on interiority and 
  affection.

---

## Example: Interiority as Plot

**Plot-first approach (no shojo depth):**
> You discover the conspiracy. The villain has been manipulating people. You confront them and stop 
> them. The world is saved.

**Shojo pacing (emotional interiority drives what you do):**
> You have suspected the conspiracy for weeks. But you have not reported it. Why? Because reporting it 
> means accusing someone you care about, and you have been *hoping* they would come to you first, admit 
> it, ask for forgiveness. That hope—that need for them to choose honesty *with you* specifically—is 
> what has kept you silent. You tell yourself it is caution. It is not. It is need.
>
> Now you are alone with them, and you *feel* the question in your chest before you speak it:
>
> "Why didn't you trust me?"
>
> Not accusation. Hurt. Your voice cracks on the last word and you hate it. That question—stripped 
> bare, asking them to look at how they made you small—is 
> the scene's core. Everything that follows, including whether they confess and whether the conspiracy 
> collapses, hinges on whether they can answer that *one thing* honestly: Did they ever think of you as 
> someone worth trusting?
>
> That is the real story. The conspiracy matters less than why you care enough to confront it, and what 
> it means if the answer is no.

Shojo places emotional truth before plot momentum. The conspiracy is the occasion; your heart is the 
story.
