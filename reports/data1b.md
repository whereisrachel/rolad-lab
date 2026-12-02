# Step 1 calibration data1b
2026-12-02T09:05:21.936Z · deck decks/final-br.ydk · 150 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 3 games gave no result, 23 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 37% of 1176 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 8% with 240 games per version, 6% with 480, 4% with 960

## 2. How games ended
- LP: 2347 (99%)
- undecided at turn limit: 4 (0%)
- judged at turn limit (board score): 23 (1%)
- Average game length: 4.0 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation -):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 0 | - |
| 7–10 | 0 | - |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.04; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 1977 | 50% |
| 7–10 | 397 | 36% |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | - | 44% |
| o_elfnote | - | 56% |
| o_typhoon | - | 50% |
| o_angelechy | - | 39% |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| decks/final-br.ydk | o_toon | second | 288 | 44% | 16.0 | 13.0 |
| decks/final-br.ydk | o_elfnote | second | 298 | 55% | 11.3 | 8.1 |
| decks/final-br.ydk | o_typhoon | second | 297 | 49% | 9.7 | 8.2 |
| decks/final-br.ydk | o_angelechy | second | 299 | 40% | 9.4 | 7.0 |
| decks/br-nofiend.ydk | o_toon | second | 298 | 44% | 16.4 | 13.3 |
| decks/br-nofiend.ydk | o_elfnote | second | 298 | 56% | 11.4 | 8.2 |
| decks/br-nofiend.ydk | o_typhoon | second | 299 | 52% | 9.7 | 8.1 |
| decks/br-nofiend.ydk | o_angelechy | second | 297 | 39% | 9.1 | 6.6 |
| **all** | **-** | **47%** |

Opponent's own turn-1 board when they go first: average 5.9 (for reference, your average going first: NaN)

## Games with no result (first 3 error tails)
- empty output
- empty output
- empty output

## Sample games to check by eye

**o_toon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 5, LP -900 / 8000)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.8 vs 5.3 (theirs was 5.3), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 5.8 vs 0.8 (theirs was 0.8), attacks 4, LP you 3000 / opp 8000
- T4 you: board 0.9 vs 5.8 (theirs was 5.8), attacks 0, LP you 3000 / opp 8000
- T5 opp: board 5.8 vs 0.9 (theirs was 0.9), attacks 2, LP you -900 / opp 8000

**o_elfnote, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -1000 / 8000)
- T1 opp: board 6.5 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.8 vs 6.5 (theirs was 6.5), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 7.5 vs 0.8 (theirs was 0.8), attacks 3, LP you -1000 / opp 8000

**o_typhoon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -400 / 8000)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.8 vs 5.3 (theirs was 5.3), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 9.3 vs 0.8 (theirs was 0.8), attacks 2, LP you -400 / opp 8000

**o_angelechy, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -1700 / 8000)
- T1 opp: board 7.9 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 7.9 (theirs was 7.9), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 9.9 vs 0.6 (theirs was 0.6), attacks 3, LP you -1700 / opp 8000

## Paired comparison: decks/final-br.ydk minus decks/br-nofiend.ydk
- 1174 paired games · difference -0.6 pts · standard error 1.8 · not distinguishable from noise
- o_toon: 0.2 pts over 286
- o_elfnote: 0.0 pts over 296
- o_typhoon: -2.7 pts over 296
- o_angelechy: 0.2 pts over 296

## By opponent board variant
| opponent | board | games | your win rate |
|---|---|---|---|
| o_toon | 1 | 198 | 35% |
| o_toon | 2 | 190 | 29% |
| o_toon | 3 | 198 | 67% |
| o_elfnote | 1 | 198 | 49% |
| o_elfnote | 2 | 200 | 76% |
| o_elfnote | 3 | 198 | 41% |
| o_typhoon | 1 | 200 | 25% |
| o_typhoon | 2 | 200 | 56% |
| o_typhoon | 3 | 196 | 71% |
| o_angelechy | 1 | 199 | 39% |
| o_angelechy | 2 | 199 | 46% |
| o_angelechy | 3 | 198 | 33% |
