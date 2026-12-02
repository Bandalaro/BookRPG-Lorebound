# Pixel Scenes - Characters, Scenes, Actions & Dialogue

10 genre title-screen scenes for a TUI. Each character is a 32x32 16-bit sprite with 4 animations: **New Game**, **Load Game**, **Settings** (idle loop + reactive lines), and **Quit** (fourth-wall threat).


---

## ACTION FANTASY - Kael Ashbrand

**Scene:** Dusk on the shattered ramparts of Castle Vharn. A torn crimson banner snaps in the wind, embers drift up from a burning valley below, and a cracked moon hangs behind the hero's flame-red hair. Palette: ember orange, steel blue, blood crimson.

**Sprite:** Kael Ashbrand - spiky flame-red hair, steel breastplate with gold trim, gauntlets, crimson cape, an oversized greatsword strapped across his back that ignites when drawn.

![scene](previews/scenes/action_fantasy_settings.gif) ![frames](previews/action_fantasy_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Pulls the greatsword off his back, raises it overhead as it ignites, then slams it down in a fiery arc that cracks the ground. | 8 |
| Load Game | Kneels at a remembered bonfire with the sword planted; embers rise, his eyes flare gold, he stands and shoulders the blade. | 6 |
| Settings | Idle loop: leans on the planted sword, cape breathing in the wind, occasional blink and smirk. | 6 |
| Quit | Points the sword straight at the player, eyes burning red, lunges into a close-up and slashes the screen open (crack + shake). | 6 |

**Dialogue**

- *New Game:* "By the Ashen Oath..." / "...a new legend begins!"
- *Load Game:* "The flame remembers..." / "Where we left off."
- *Settings:*
  - `enter`: "Tuning your gear? Smart. Even I sharpen my blade." / "Settings, huh? Make it quick, the horde is marching."
  - `volume_up`: "LOUDER! Let the war drums shake the mountains!"
  - `volume_down`: "Quiet... good. I can hear them sneaking up now."
  - `difficulty`: "Hard mode? Finally, a worthy hero." / "Easy mode? ...I won't tell anyone."
  - `controls`: "Rebind whatever you like. My sword arm stays the same."
  - `text_speed`: "Faster text, faster fights. I like you."
  - `idle`: "*cracks knuckles*" / "My cape does this on its own. Don't ask." / "Still here? The dragon isn't going to slay itself."
  - `back`: "Back to the battlefield!"
- *Quit (in order):* "...Wait. You're LEAVING?" → "The Demon Lord still breathes. The realm still burns." → "And YOU... you're reaching for the close button." → "I can see you, you know. Through the glass." → "Next time you quit, I cut the cord myself."

---

## ROMANCE - Elise Moreau

**Scene:** A walled garden at golden hour. Cherry blossoms drift across a white gazebo, a fountain glitters, and the sky fades from peach to lavender. Soft bloom, pink petals, warm light.

**Sprite:** Elise Moreau - long wavy rose-pink hair with a red flower, white sundress with pink sash, magenta eyes, permanent faint blush. Sweet... until you try to leave.

![scene](previews/scenes/romance_settings.gif) ![frames](previews/romance_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Hides something behind her back, blushes, then holds out a rose to the player as petals and hearts float up. | 7 |
| Load Game | Reads your old letter, smiles, and hugs it to her chest - she knew you would come back. | 5 |
| Settings | Idle loop: sways shyly with hands behind her back, blinks, occasionally beams and blushes. | 6 |
| Quit | Shock, then tears, then her eyes go blank. She smiles, pulls a knife from behind her back, and fills the screen with a yandere grin as a heart cracks across the glass. | 7 |

**Dialogue**

- *New Game:* "Oh! You're finally here..." / "I... I picked this for you." / "Let's write our story from page one."
- *Load Game:* "Your last letter... I kept it." / "I knew you'd come back to me."
- *Settings:*
  - `enter`: "Making things comfy for us? That's so sweet." / "Take your time. I'll wait. I'm very good at waiting."
  - `volume_up`: "Turn it up! I want you to hear my heartbeat."
  - `volume_down`: "Shh... just us now."
  - `difficulty`: "Don't make it too hard... I want you to reach my route." / "Hard mode? You'd fight the world for me?"
  - `controls`: "As long as one button means "stay with Elise"."
  - `text_speed`: "Slow down... I want every word to last."
  - `idle`: "*hums softly*" / "You have such nice eyes. I can tell from here." / "Your webcam light is off, right? ...Right."
  - `back`: "Back to us!"
- *Quit (in order):* "You're... going? Already?" → "But you promised. You PROMISED you'd stay." → "..." → "Hehe. It's okay. I understand." → "If you close this window, I'll just open it again. From YOUR side." → "Forever means forever, darling. ♥"

---

## WUXIA - Lin Feng

**Scene:** A moonlit bamboo forest above a misty gorge. Stalks sway, leaves spiral down, and a stone path leads to a mountain sect gate with red lanterns. Ink-wash greys, jade greens, single red accents.

**Sprite:** Lin Feng - black topknot with a jade hairpin and a long tail, white cross-collar hanfu robe with jade sash, a slim jian with a red tassel worn at the hip.

![scene](previews/scenes/wuxia_settings.gif) ![frames](previews/wuxia_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Performs a fist-and-palm salute with eyes closed, then draws the jian in two lightning qi-arcs and settles into stance. | 6 |
| Load Game | Meditates in a crouched lotus as jade qi spirals up around him; his eyes open glowing and he rises, hands behind his back. | 5 |
| Settings | Idle loop: hands clasped behind his back, hair tail swaying in the breeze, leaves drifting, calm blink. | 6 |
| Quit | Qi flares, he vanishes into an afterimage, reappears as a glowing close-up, and a single cut slices the screen in half. | 7 |

**Dialogue**

- *New Game:* "This humble one greets you." / "The jianghu awaits. Draw your blade."
- *Load Game:* "Circulating qi... recalling the path." / "My cultivation is intact. We continue."
- *Settings:*
  - `enter`: "A wise cultivator tends the root before the branch." / "Adjust your meridians, friend."
  - `volume_up`: "The thunder of a thousand sects!"
  - `volume_down`: "Silence. The way a true master moves."
  - `difficulty`: "Higher difficulty? Your dao heart is firm." / "Lower? Even masters began as outer disciples."
  - `controls`: "Changing your stance? Water adapts to the vessel."
  - `text_speed`: "Fast as a Lightning Step. Good."
  - `idle`: "*a leaf lands on his sword; it splits in two*" / "Patience is also a technique." / "Your posture is poor. Sit up."
  - `back`: "Return to the path."
- *Quit (in order):* "Leaving in the middle of a duel?" → "In the martial world, that is called... running." → "Behind you? No..." → "In front of you. Inside the glass." → "Nine Heavens Severing Sword. Your screen has already been cut."

---

## REGRESSION - Seo Jin-woo

**Scene:** A rain-frozen city street at the exact second of the world's end: raindrops hang in the air, a cracked clock tower looms, and a golden dial ticks backward across the sky. Desaturated greys with gold light.

**Sprite:** Seo Jin-woo, the Regressor - messy dark-indigo hair with a single white streak, gold eyes, long black coat over a grey shirt, holding a brass pocket watch that rewinds time.

![scene](previews/scenes/regression_settings.gif) ![frames](previews/regression_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Opens the pocket watch with eyes closed; a giant golden clock spins up behind him, time snaps (flash/invert) and he smirks - turn one. | 7 |
| Load Game | The clock spins in reverse in blue, his afterimages stutter and glitch backward, landing on the saved moment. | 6 |
| Settings | Idle loop: flips the pocket watch open and shut, glances at the player, bored-smirk. | 6 |
| Quit | Counts your quit attempts, rewinds time with glitching afterimages, then a gold-eyed close-up inside the clock promises you'll come back. | 7 |

**Dialogue**

- *New Game:* "...So this is turn one again." / "This time, I already know how it ends."
- *Load Game:* "Rewinding to the last checkpoint." / "Same day. Same rain. Same you."
- *Settings:*
  - `enter`: "You changed these last loop too." / "Go ahead. I've seen every combination."
  - `volume_up`: "Louder? In loop #212 that broke your speakers."
  - `volume_down`: "Quieter. Good. You chose that in 87% of loops."
  - `difficulty`: "Hard? You die on floor 3. Trust me." / "Easy is fine. Survival is the only stat that matters."
  - `controls`: "You're going to put dodge on Space. You always do."
  - `text_speed`: "Skip the text. I've read it a thousand times."
  - `idle`: "*click... click... click* (the watch)" / "Tick. Tock." / "In 4 seconds, you'll move your mouse."
  - `back`: "Back to the timeline."
- *Quit (in order):* "Ah. You're quitting again." → "This is attempt #1,043. I've counted every one." → "Every time you leave, I turn back the clock..." → "...and you always, ALWAYS come back. See you in a minute."

---

## HORROR - The Girl in Room 13

**Scene:** A rotting hotel corridor lit by one buzzing fluorescent tube that keeps dying. Door 13 hangs open into pure black, the wallpaper peels, and something dark seeps across the carpet. Sickly greens, bone white, deep red.

**Sprite:** The Girl in Room 13 - corpse-pale skin, floor-length black hair hanging over her face with one red eye showing through, a stained white nightgown, barefoot, clutching a stitched doll.

![scene](previews/scenes/horror_settings.gif) ![frames](previews/horror_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Blackout, flicker - she appears, vanishes, appears closer, tilts her head, and offers you her doll. | 6 |
| Load Game | She glitches into existence through static, steps closer in the dark, blood starting to drip from beneath her hair. | 4 |
| Settings | Idle loop: stands perfectly still... then a single-frame twitch/glitch, her head tilting. | 6 |
| Quit | Blackout, she crawls closer, then her face slams into the screen; bloody handprints smear the glass and static swallows everything. | 7 |

**Dialogue**

- *New Game:* "You opened the door." / "Will you play with me?" / "Until the morning?"
- *Load Game:* "You came back." / "I kept your place warm. It was so cold without you."
- *Settings:*
  - `enter`: "Are you making it brighter? It won't help." / "I like watching you change things."
  - `volume_up`: "Louder. So you can hear me breathing."
  - `volume_down`: "Quieter... now you can hear the scratching. In your walls."
  - `difficulty`: "Easy, hard... I'll find you either way."
  - `controls`: "None of your buttons make me go away."
  - `text_speed`: "Slow... slow... I have all night."
  - `idle`: "..." / "*the lights flicker*" / "Your room is very dark too."
  - `back`: "Come back. Come back. Come back."
- *Quit (in order):* "Where are you going?" → "There is no "quit" in Room 13." → "I'm not in the game anymore." → "Don't look at the screen. Look behind you."

---

## CYBER WORLD - NYX-07

**Scene:** A rain-slick rooftop in Neo-Kowloon 2099. Holo-billboards flicker in pink and cyan, drones streak past, and a waterfall of green code pours down the skyscraper behind. Black, magenta, electric cyan.

**Sprite:** NYX-07 - netrunner with an undercut and neon-pink hair edge, cyan cyber-eyes, chrome cybernetic right arm with glowing joints, black techwear jacket with neon piping.

![scene](previews/scenes/cyber_world_settings.gif) ![frames](previews/cyber_world_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Flicks open a holo-panel with the chrome arm, code rain floods the background, her eyes light cyan and she points at you - connection established. | 8 |
| Load Game | A holo-panel loading bar fills pink pixel by pixel; she grins as the save shard decrypts with a glitch. | 7 |
| Settings | Idle loop: swiping and tapping a small holo-panel, neon flicker, occasional glitch. | 6 |
| Quit | Reaches through the screen with the cyber arm, glitches into your terminal, and a code-rain close-up threatens your home directory. | 7 |

**Dialogue**

- *New Game:* "Jacking in..." / "Connection established. Welcome to the Grid, choom."
- *Load Game:* "Decrypting save shard..." / "Memory restored. Ghost still in the shell."
- *Settings:*
  - `enter`: "Tweaking your config? I already did. You're welcome." / "Settings menu. Basically my living room."
  - `volume_up`: "Crank it. Let the synthwave bleed."
  - `volume_down`: "Stealth mode. ICE can't hear us now."
  - `difficulty`: "Hard mode = more black ICE. Delicious." / "Easy? I'll overclock you later."
  - `controls`: "Rebinding keys? Your keyboard is running a 2019 driver, btw."
  - `text_speed`: "Text at 9600 baud? Let's go faster."
  - `idle`: "*taps holo-panel*" / "Your CPU is at 34%. Bored?" / "Nice wallpaper. Saw it through your desktop."
  - `back`: "Re-routing to main."
- *Quit (in order):* "Disconnecting? Cute." → "Your firewall is made of tissue paper, by the way." → "I'm in your terminal now. Nice $HOME directory." → "rm -rf ~/ ...relax. Just kidding. This time."

---

## CRIME - Vince "Crowbar" Doyle

**Scene:** A rain-drowned alley behind a pawn shop at 3 AM. A buzzing red "PAWN" sign half-burnt out, puddles reflecting police lights two streets away, a getaway van idling. Wet blues, sodium orange, red neon.

**Sprite:** Vince "Crowbar" Doyle - grey knit beanie, dark bandana mask over the lower face, olive hoodie, jeans and worn boots, never without a red crowbar.

![scene](previews/scenes/crime_settings.gif) ![frames](previews/crime_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Taps the crowbar into his palm while explaining the job, glances left and right, then raises the crowbar - let's go. | 7 |
| Load Game | Counts a stack of cash as bills flutter around him, then shoulders the crowbar, satisfied. | 5 |
| Settings | Idle loop: crowbar resting on his shoulder, shifting weight, glaring now and then. | 6 |
| Quit | Steps up pointing at you, gets in your face, and swings the crowbar straight into the screen - it shatters. | 6 |

**Dialogue**

- *New Game:* "Alright. Here's the job." / "In, out, nobody gets hurt." / "...Mostly nobody."
- *Load Game:* "Counting the take from last time..." / "It's all here. Back to work."
- *Settings:*
  - `enter`: "Fiddling with dials? Make it fast, cops do rounds at 3:15." / "Change what you want. Don't touch my cut."
  - `volume_up`: "Turn it up, cover the noise of the drill."
  - `volume_down`: "Quiet. Good. Walls got ears."
  - `difficulty`: "Hard mode means more heat. I like heat." / "Easy? What, you scared of a little jail time?"
  - `controls`: "Just make sure "run" is easy to reach."
  - `text_speed`: "Talk fast. We don't got all night."
  - `idle`: "*taps crowbar on palm*" / "You hear sirens? ...Nah." / "Nice house you got there. Lot of windows."
  - `back`: "Back to the job."
- *Quit (in order):* "Whoa whoa whoa. Where you think you're going?" → "You know the face. You know the crew." → "And I know your IP. Real chatty little thing." → "Nobody walks out on a job half done." → "Oops. Your screen slipped."

---

## DETECTIVE - Inspector Hale

**Scene:** A smoke-filled 1940s detective office. Rain streaks the window, neon from the street bleeds through the blinds in stripes, a desk lamp lights a cork board of red-string clues. Sepia, amber, deep shadow.

**Sprite:** Inspector Hale - brown fedora with a black band casting shadow over the eyes, tan trench coat, white shirt and maroon tie, magnifying glass in hand, notebook in the coat pocket.

![scene](previews/scenes/detective_settings.gif) ![frames](previews/detective_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Sweeps the magnifying glass across the scene, lifts it with a smirk, jots in his notebook, and tips his hat. | 7 |
| Load Game | Flips through his case notebook, finds the page, and points at you - "where were we". | 5 |
| Settings | Idle loop: hand on hip, rain outside, occasionally touches the brim of his fedora. | 6 |
| Quit | Puts the magnifier against the screen - a giant eye stares at you - writes YOU down as the suspect, then a close-up warning shot cracks the glass. | 6 |

**Dialogue**

- *New Game:* "Hmm. Fingerprints. Cigarette ash. A dropped cufflink..." / "A new case lands on my desk." / "Let's find out who did it."
- *Load Game:* "Case file... page 47... where were we?" / "Ah. Right. The butler had an alibi. The cat did not."
- *Settings:*
  - `enter`: "Checking the evidence locker, eh?" / "Go ahead, adjust. Every detail matters."
  - `volume_up`: "Louder. I want to hear every lie clearly."
  - `volume_down`: "Quieter. Suspects talk more when it's quiet."
  - `difficulty`: "Hard mode: fewer clues, more liars. My kind of town." / "Easy mode? Even rookies close cases."
  - `controls`: "Rebinding keys... suspicious. What are you hiding?"
  - `text_speed`: "Read it slow. The truth hides in the details."
  - `idle`: "*adjusts fedora*" / "The rain never stops in this city." / "You've been on this menu 40 seconds. Noted."
  - `back`: "Back to the case."
- *Quit (in order):* "Leaving the scene of a crime?" → "Hold still. Let me take a closer look at you." → "Shifty eyes. Sweaty palms. Hand on the mouse..." → "*scribbles* "Suspect: the one holding the controller."" → "Don't leave town. I know where your save file lives." → "*click* That was a warning shot."

---

## MAFIA - Don Salvatore

**Scene:** The back room of Trattoria Bellini after closing. One green-shaded lamp swings over a poker table, cigar smoke curls through the light, a portrait of the old Don watches from the wall. Black, deep red, gold, wood brown.

**Sprite:** Don Salvatore - slicked-back black hair, scar over the right eye, stubble, pinstripe black suit with a red tie and red rose pin, black leather gloves, cigar always lit. Tommy gun under the table.

![scene](previews/scenes/mafia_settings.gif) ![frames](previews/mafia_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Puffs his cigar, smirks, and extends a gloved hand for you to shake - welcome to the family. | 5 |
| Load Game | Lights a fresh cigar with a flick of flame, exhales slow smoke, and nods - business continues. | 6 |
| Settings | Idle loop: smoking, adjusting his tie, a slow knowing smirk. | 6 |
| Quit | The cigar drops. He lifts a tommy gun and rakes the screen - bullet holes stay in the glass during the close-up "Capisce?". | 7 |

**Dialogue**

- *New Game:* "So. You came to see the Don." / "Shake my hand." / "Welcome to the family. From now on, you owe me a favor."
- *Load Game:* "Ah. You remember the family." / "Business continues, as always."
- *Settings:*
  - `enter`: "You want to change things? Ask nicely." / "Adjust what you like. The family adjusts too."
  - `volume_up`: "Louder. Let the whole city hear who's in charge."
  - `volume_down`: "Quiet. Good. Business is best done quietly."
  - `difficulty`: "Hard? I respect that." / "Easy? Hm. My nephew plays on easy."
  - `controls`: "Keys, buttons... in my day we just used our fists."
  - `text_speed`: "Don't rush the Don."
  - `idle`: "*puffs cigar*" / "Nice family you got. Shame if something happened to your save data." / "You still owe me that favor."
  - `back`: "Back to business."
- *Quit (in order):* "You're leaving? Without saying goodbye?" → "That's... disrespectful." → "In this family, nobody walks out." → "Nobody. Capisce?"

---

## MYSTERY - The Archivist

**Scene:** An endless spiral library lost in fog. Shelves climb into darkness, lanterns float on their own, loose pages drift upward, and somewhere a clock with no hands ticks. Midnight blue, candle gold, ghost-mint.

**Sprite:** The Archivist - a tall figure in a deep navy hooded cloak; inside the hood is only darkness and two mint-green glowing eyes. Carries a brass lantern and an untitled book. Gold clasp at the collar.

![scene](previews/scenes/mystery_settings.gif) ![frames](previews/mystery_sheet.png)

| Menu | Action | Frames |
|---|---|---|
| New Game | Eyes open in the hood; raises the lantern high (it flares gold) and opens a blank book as pages swirl upward. | 7 |
| Load Game | Flips through book after book, then the eyes and the grin glow mint - your bookmark is found. | 6 |
| Settings | Idle loop: lantern swaying gently, pages drifting, a slow blink in the dark. | 6 |
| Quit | The lantern goes out. Only the eyes remain... closer... then a grinning close-up promises it lives in your black screen's reflection. | 6 |

**Dialogue**

- *New Game:* "Ah. A new reader." / "Every story here is unfinished. Yours begins now."
- *Load Game:* "Shelf 9... row 13... volume of you." / "Found it. Your bookmark is right where you left it."
- *Settings:*
  - `enter`: "Rearranging the shelves? Mind the dust." / "Some settings are better left... unsettled."
  - `volume_up`: "Louder. Let the books whisper."
  - `volume_down`: "Softer. Listen. Do you hear the pages turning on their own?"
  - `difficulty`: "Harder riddles, fewer answers. Delightful." / "Easier? Every mystery still ends the same."
  - `controls`: "Change the keys. The doors here open for other reasons."
  - `text_speed`: "Read slowly. The words change if you rush."
  - `idle`: "*the lantern flickers*" / "There is a book here with your name on it. It's not finished." / "Who is standing behind you in the reflection?"
  - `back`: "Return to the story."
- *Quit (in order):* "Closing the book before the last chapter?" → "Very well. Let me dim the lights for you." → "..." → "Close the window if you like." → "I'll still be there... in the reflection of your black screen."
