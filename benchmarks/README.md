# Tests and benchmarks

Every test here is a script: no one plays it by hand or judges the answers. The scripts are kept private. This page
says what each one does, and `results/` holds its raw output.

| # | Test | Status |
|---|---|---|
| 1 | Dice ledger: replay and tampering | Done |
| 2 | Bad save changes | Done |
| 3 | Character secrets | Done |
| 4 | Memory search at 50, 100 and 250 turns | Done |
| 5 | App size, start time and memory use | Next |
| 6 | Comparison with embedding search | Planned |
| 7 | 50 tricky player prompts on a real AI | Planned |
| 8 | Full long games on a real AI | Planned |

## Tests 1 to 3 (24 December 2026)

Offline, with a fixed random seed (20261224) and no AI model. They run the Python engine's real code. The Rust engine has the same fixes, checked by its
own test suite (366 passed, 0 failed, 7 skipped by default), but these three scripts have not been run against it. Together they take
about 40 seconds on a laptop (Intel i7-11800H, 16 GB RAM).

The first run found real bugs. We fixed them and ran the same tests again, so both runs are shown.

### 1. Dice ledger

Rolls 100 turns of dice, then edits the saved ledger in different ways and checks whether `/verify` notices.

| Check | Before the fixes | After |
|---|---|---|
| Same seed gives an identical ledger | Yes | Yes |
| One character changed, in a way that alters a roll or its record | 13,158 of 13,159 caught | 13,159 of 13,159 caught |
| One roll deleted from the middle | 99 of 99 caught | 99 of 99 caught |
| Two neighbouring rolls swapped | 99 of 99 caught | 99 of 99 caught |
| The newest rolls deleted | **0 of 99 caught** | 99 of 99 caught |

Each of the ledger's 13,300 characters was changed once. The other 141 changes altered no roll: they touched a title or a
space, or wrote `4` as `04`.

**Limit:** the ledger is tamper-evident, not tamper-proof. The seed is in the player's own save, so someone could rebuild
the whole ledger, or edit the saved dice position to match a shortened one.

### 2. Bad save changes

Sends 1,216 batches of changes (3,035 in all) through the function every played turn uses to save. 16 batches are
hand-written attacks and 1,200 are random. After each one, the script checks the save: no negative money, no broken
numbers, no edits to dice, turn numbers or past turns, and nothing written outside the save folder.

| Check | Before the fixes | After |
|---|---|---|
| Batches that left a broken save | **86** | 0 |
| Batches that crashed the save step | **2** | 0 |

Before the fixes, a change could add lines to the dice ledger, change the dice seed, rewrite a past turn or set money below
zero.

**Limit:** this shows the listed rules held for these inputs. It doesn't prove that no bad input exists.

### 3. Character secrets

Builds 25 small worlds where each character knows one secret, then checks the exact information the game would give each
character's AI.

| Check | Before the fixes | After |
|---|---|---|
| Characters given their own secret (they should be) | 125 of 125 | 125 of 125 |
| Characters given another character's own secret | 0 of 500 | 0 of 500 |
| Characters given what only one other character knows about someone | **25 of 100** | 0 of 100 |
| Characters given a hidden Game Master secret | 0 of 100 | 0 of 100 |
| Memory searches that returned a Game Master secret | 0 of 300 | 0 of 300 |

All 25 leaks had one cause: a character with no card yet was given what others knew about them.

**Limit:** this tests what the AI is *given*, not what it writes. In our earlier games on a real AI, the story still leaked
a secret in 2 of 9 games.

## Test 4: memory search in long games (24 December 2026)

Offline, with no AI model. It asks 32 questions whose answers sit in the oldest 44 turns, then makes the game longer with
newer turns that name the same people and places and reuse words from the questions, but hold no answers. Each longer length is
run with five different sets of added turns, and the table shows the average.

The first run showed that our search did worse than simple keyword search in long games. It mixed word matches equally with
turns that mention the same people, so recent turns about those people pushed out the old turn that had the answer. Word
matches now come first. Both runs are shown.

**An old turn holding the answer was in the first 5 results:**

| Method | 44 turns | 50 | 100 | 250 |
|---|---|---|---|---|
| Newest 5 turns only | 9.4% | 0% | 0% | 0% |
| Keyword search, every word must match | 21.9% | 18.8% | 15.6% | 15.6% |
| Keyword search, any word may match | 90.6% | 90.6% | 84.4% | **84.4%** |
| Our full memory search (`/recall`), before | 93.8% | 88.7% | 77.5% | 75.6% |
| **Our full memory search, now** | **93.8%** | **93.8%** | **86.3%** | 82.5% |

**It was in the first 3 results, which is the most past scenes the AI is shown each turn:**

| Method | 44 turns | 50 | 100 | 250 |
|---|---|---|---|---|
| Keyword search, any word may match | 87.5% | 85.0% | **84.4%** | **84.4%** |
| What the AI is shown, before | 75.0% | 74.4% | 71.9% | 70.0% |
| **What the AI is shown, now** | **90.6%** | **88.1%** | 83.1% | 77.5% |
| With search hints (simulated), before | 87.5% | 89.4% | 83.1% | 78.1% |
| With search hints (simulated), now | 96.9% | 96.9% | 94.4% | 89.4% |

**At 250 turns, simple keyword search is still slightly ahead** unless the AI's search hints help.

| Cost, now | 44 turns | 50 | 100 | 250 |
|---|---|---|---|---|
| Finding memories for one turn (median) | 32 ms | 36 ms | 48 ms | 92 ms |
| Adding one new turn to the index | 21 ms | 22 ms | 35 ms | 59 ms |
| Size of the memory text given to the AI (average) | 404 characters | 411 | 417 | 410 |

Times come from one run on a busy laptop, with four copies of the test running at once. An earlier run took up to 2.7 times
as long, so treat them as rough.

**Limits:** we wrote the questions, the story and the added turns ourselves, and 32 questions is a small set: one question is
about 3 points. The search hints are written by hand, where a real game gets them from the AI. Eight of the 40 original
questions were left out because, in a longer game, newer turns also answer them. We chose the fix using the same questions with
different added turns, so it has not been checked on new questions.
