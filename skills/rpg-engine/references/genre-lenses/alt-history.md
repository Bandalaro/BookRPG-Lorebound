# Alt-History Lens

> **Opt-in only.** This lens is inactive unless `genre_lens: alt-history` is set in `CAMPAIGN.md`.
> When absent or blank, standard behavior applies — no behavior change, no new mechanic.

The alt-history lens covers worlds where **one event went the other way** — a battle lost, a ruler who lived, an invention that came a century early, an empire that never fell — and the present (or a past) is built honestly on that change. The pleasure is recognition and difference: the familiar street with a foreign flag, the famous name in an unfamiliar job. It leans on **`WORLD.md` and `FACTIONS.md`** (the changed public world and its powers), **`GM_SECRET.md ## Hidden facts`** (the full causal chain from the divergence), **`canon_policy`** (the divergence is locked), and **`living-world.md` C4** (people think like their own altered century).

**How it differs from its siblings.** *Alt-history:* the world **already** diverged; nobody travels; the hero is a native of the changed world. *Time-travel* ([`time-travel.md`](./time-travel.md)): visitors move between eras and cause changes. *Political-intrigue* ([`political-intrigue.md`](./political-intrigue.md)): power games in any setting; alt-history supplies the stage, and may borrow intrigue. *Steampunk* ([`steampunk.md`](./steampunk.md)): an aesthetic of anachronistic tech; alt-history is about consequence, not style.

---

## Pacing

Alt-history runs on **the familiar → the fracture → the pressure point → the hinge**:

1. **The familiar** — open somewhere a player recognises, made strange: a capital, a port, a family dinner, rendered as the divergence would have left it. Let the differences surface through ordinary details (currency, a newspaper headline, who salutes whom).
2. **The fracture** — the hero touches the seam of the changed history: a suppressed document, a rebel cell, a border incident, a scientist with a dangerous idea. The world's official story and its real one part ways.
3. **The pressure point** — the altered world faces a crisis of its own making. Fronts mature: a war the real world never had, a revolution delayed by eighty years, a plague the changed medicine missed.
4. **The hinge** — the hero's choice tilts this world's history again. Alt-history ends with a second divergence the player made.

**Key discipline:** **every difference must follow from the divergence.** Before inventing an altered fact, the Director traces it back to the point of change. Arbitrary weirdness breaks the genre; plausible consequence is the genre.

---

## Engine Hooks

| Hook | Cite | Tuning |
|---|---|---|
| The point of divergence | `CAMPAIGN.md` `canon_policy` (locked facts cannot be reopened) | Lock the divergence at genesis in plain words ("the fleet sank in the storm of the year 1588-equivalent; the invasion never came"). It never moves. Every later world fact must be consistent with it. |
| The causal chain | `GM_SECRET.md ## Hidden facts` (class: gm-secret) | Keep the chain from divergence to present as dated entries: who rose, who fell, which inventions came early or late, what was suppressed. The Director reads it before inventing any new historical detail. |
| The altered public world | `WORLD.md`, `GAZETTEER.md`, `FACTIONS.md` (provenance on every line) | Borders, capitals, ruling powers and their rankings reflect the change. Use original names for invented states and dynasties; real places keep real geography. |
| Official history vs truth | `KNOWLEDGE.md` status `confirmed \| known \| suspected \| rumor \| false`; class `player-visible`, `gm-secret` | The regime's version is `known` to most NPCs; the truth begins as the hero's `rumor` or `suspected`. A row flips to `false` when the hero proves a cover-up, under `[Tnnnn]`. |
| History's own pressure | `GM_SECRET.md ## Story fronts` (`clock`, `next`, `tag`) | The crises the divergence created are fronts (`front:succession-war`, `front:colonial-uprising`). Use the `political` tag for dynastic matches between houses (`living-world.md` C2b). |
| Period mindset | `living-world.md` C4 (noble/feudal, modern/crime, sci-fi as fits) | NPCs think like people of *this* history: a world where an empire never fell has different norms of rank, faith and loyalty. The hero's values may be the altered world's, not ours. |
| The years in between | `absolute_day`, `world_date`; `living-world.md` C3 | Set the calendar to the altered world's dating (a dynasty's regnal years, a different epoch) and do the math on `absolute_day`. |

---

## NPC Emphasis

- **Natives do not know they are in an alternate history.** To them this is simply history. Nobody winks at the player; the irony belongs to the reader.
- **Famous-name cameos stay modest.** A real person may appear in a changed role in the background (a painter who became a general's clerk) — treated seriously, never sexualised, never given glamour for real crimes, never used to launder a real hate movement. Lead roles go to original characters.
- **Ordinary people carry the change.** The divergence is felt in a shopkeeper's rationing book, a soldier's conscription, a mixed marriage that is legal here and was not there (or the reverse). Make the consequence personal.
- **Regimes are coherent.** Every power believes its own story. Villains have a worldview that makes sense from inside the altered century (C4), which makes them more frightening, not less.
- **Dissidents pay.** Those who know the truth or fight the order face a real price — exile, prison, a family in danger. Per C0, the state always makes a move.

---

## Optional Presets

```
althist_focus: present   # or: past | cold-war
```

- **`present`** — the hero lives in the altered *now*: phones in a world where a different empire set the standards, a border that never opened. Recognition humor and creeping dread.
- **`past`** — play happens in the years just after the divergence: the world is still choosing. Fronts are big and fast; the hero can still matter at the hinge.
- **`cold-war`** — two (or more) altered blocs locked in standoff. Espionage, proxy wars and propaganda; pairs with [`espionage.md`](./espionage.md).

**Real history is treated seriously.** Real atrocities, genocides and real hate movements are **never glorified, never made aspirational, never presented as a better world**. A setting where a real tyranny won is played as the horror it is, from the viewpoint of those it crushes or those who resist it; its symbols and slogans are not celebrated. Real faiths are respected per the Mythic Respect Rules ([`mythic.md`](./mythic.md)).

**Rating ceiling.** At `standard`, the altered world's violence is real: a border shooting, a street riot put down with batons, a show trial, an execution reported and felt. At `mature-18`, alt-history goes to the edge of what history itself did — occupation with curfews and reprisals, secret police interrogations with torture and its aftermath, partisans and collaborators shot against a wall, a famine the regime caused shown in a single village, slavery or forced labour never softened, war atrocity seen through survivors, moral collapse in a hero who informs on a neighbour to save a child, and adult romance across a forbidden line played to the door and faded per `integrity.md §7`. Sexual violence may exist as consequence and backstory, offscreen, never eroticised. Slurs appear only in a villain's mouth, never aimed at real groups as the work's voice.

---

## Tropes to Embrace and to Avoid

**Embrace:** the newspaper headline that tells the player everything, the familiar landmark with a different name, the family photograph with an uncle in an unfamiliar uniform, the suppressed archive, the small hinge choice that history turns on, the regime official who is kind at home.

**Avoid:** differences with no cause, "what if the bad guys won" as cool aesthetics, real atrocities as backdrop flavour, real figures as heroes of invented triumphs, and natives who think like twenty-first-century tourists.

---

## Example: Soft Move vs. Hard Move

**Soft move (texture).** The hero buys bread with a coin stamped with a queen who, in our world, died at nineteen. The baker grumbles about the new tariffs on Andalusian wheat "since the Pact was renewed." The Director adds nothing mechanical; the world has spoken, and the player has learned something.

**Hard move (consequence).** The hero is caught with a pamphlet reprinting the original treaty — the one the official histories say was never signed. The `front:the-quiet-office` clock advances, the hero's cousin at the ministry is questioned, the hero's `RELATIONSHIPS.md` `fear` toward the inspector rises under `[Tnnnn]`, and the inspector, pouring tea, says: "Your grandfather made the same mistake. Ask your mother how that ended."

---

## Recommended CAMPAIGN Defaults

> Suggestions only — offered at genesis (P2) BEFORE `LOCKED: true`; the player confirms. Nothing is auto-applied; nothing is read mid-campaign. This is not a mechanic and never overrides a locked field.

| CAMPAIGN field | Suggested | Why |
|---|---|---|
| `narration_style` | `literary` or `cinematic` | The difference shows through detail; literary lets the texture breathe. |
| `scene_length` | `standard` | Room for both the familiar and the strange in every scene. |
| `content_rating` | `standard` | Historical weight without lingering gore. `mature-18` for occupation, secret police and atrocity's aftermath (see Rating ceiling); sexual content fades per `integrity.md §7`. |
| `canon_policy` | locked facts cannot be reopened | The divergence is the contract; nothing may quietly undo it. |
| `tracks` | `{ suspicion: 5 }` | How much the altered world's authorities are watching the hero. |

---

## Power ceiling

> POWER-01 (`power.md`): this world tops out at **heightened** (peak human: legends of skill and nerve, never true magic; scale x2: a crowd / a building). Size skills, items and foes inside it; anything above is a rare omen or reskinned down, never refused. The apps read the same tier from `power_profiles.json`.

## Cross-References

- `state-files/world-and-belief.md` — `WORLD.md`, `KNOWLEDGE.md` statuses and classes, `RELATIONSHIPS.md`.
- `state-files/engine-ledgers.md` — `GM_SECRET.md ## Hidden facts`, `## Story fronts`.
- `living-world.md` — C0 forward motion, C2b political fronts, C3 time, C4 genre mentality.
- `world-genesis.md` — building `GAZETTEER.md`, `FACTIONS.md`, `NPCS.md` from the divergence.
- `integrity.md` — §7 content rating and the fade.
- Related lenses: [`time-travel.md`](./time-travel.md), [`political-intrigue.md`](./political-intrigue.md), [`espionage.md`](./espionage.md), [`dystopian.md`](./dystopian.md), [`military.md`](./military.md), [`mythic.md`](./mythic.md).
