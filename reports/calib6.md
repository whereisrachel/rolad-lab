# Step 1 calibration calib6
2026-12-01T18:19:50.801Z · deck decks/final-br.ydk · 40 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 2 games gave no result, 7 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 31% of 311 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 7% with 240 games per version, 5% with 480, 4% with 960

## 2. How games ended
- LP: 595 (94%)
- judged at turn limit (board score): 35 (6%)
- undecided at turn limit: 1 (0%)
- Average game length: 5.5 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation -):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 0 | - |
| 7–10 | 0 | - |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.12; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 524 | 33% |
| 7–10 | 107 | 26% |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | - | 28% |
| o_elfnote | - | 47% |
| o_typhoon | - | 28% |
| o_angelechy | - | 26% |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| decks/final-br.ydk | o_toon | second | 79 | 34% | 17.6 | 14.7 |
| decks/final-br.ydk | o_elfnote | second | 78 | 62% | 13.3 | 9.7 |
| decks/final-br.ydk | o_typhoon | second | 79 | 43% | 12.7 | 11.2 |
| decks/final-br.ydk | o_angelechy | second | 79 | 43% | 10.3 | 7.8 |
| decks/control-weak.ydk | o_toon | second | 79 | 22% | 17.4 | 15.3 |
| decks/control-weak.ydk | o_elfnote | second | 80 | 33% | 15.0 | 12.4 |
| decks/control-weak.ydk | o_typhoon | second | 77 | 13% | 13.1 | 11.9 |
| decks/control-weak.ydk | o_angelechy | second | 80 | 9% | 9.8 | 8.3 |
| **all** | **-** | **32%** |

Opponent's own turn-1 board when they go first: average 5.6 (for reference, your average going first: NaN)

## Games with no result (first 3 error tails)
- empty output
- empty output

## Sample games to check by eye

**o_toon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 5, LP -1500 / 8000)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 5.3 (theirs was 5.3), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 8.0 vs 0.6 (theirs was 0.6), attacks 2, LP you 4500 / opp 8000
- T4 you: board 0.8 vs 8.0 (theirs was 8.0), attacks 0, LP you 4500 / opp 8000
- T5 opp: board 8.5 vs 0.8 (theirs was 0.8), attacks 4, LP you -1500 / opp 8000

**o_elfnote, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 5, LP -700 / 4700)
- T1 opp: board 5.0 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 5.0 (theirs was 5.0), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 7.0 vs 0.6 (theirs was 0.6), attacks 4, LP you 3200 / opp 8000
- T4 you: board 0.6 vs 7.0 (theirs was 7.0), attacks 2, LP you 3200 / opp 4700
- T5 opp: board 7.0 vs 0.4 (theirs was 0.4), attacks 3, LP you -700 / opp 4700

**o_typhoon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -800 / 8000)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.8 vs 5.3 (theirs was 5.3), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 11.0 vs 0.8 (theirs was 0.8), attacks 3, LP you -800 / opp 8000

**o_angelechy, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -2200 / 8000)
- T1 opp: board 7.9 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 7.9 (theirs was 7.9), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 10.0 vs 0.6 (theirs was 0.6), attacks 3, LP you -2200 / opp 8000

## Paired comparison: decks/final-br.ydk minus decks/control-weak.ydk
- 311 paired games · difference 26.5 pts · standard error 3.3 · REAL difference (over 2 SE)
- o_toon: 11.5 pts over 78
- o_elfnote: 30.1 pts over 78
- o_typhoon: 30.3 pts over 76
- o_angelechy: 34.2 pts over 79

## By opponent board variant
| opponent | board | games | your win rate |
|---|---|---|---|
| o_toon | 1 | 56 | 13% |
| o_toon | 2 | 51 | 18% |
| o_toon | 3 | 51 | 55% |
| o_elfnote | 1 | 56 | 50% |
| o_elfnote | 2 | 50 | 62% |
| o_elfnote | 3 | 52 | 30% |
| o_typhoon | 1 | 53 | 15% |
| o_typhoon | 2 | 52 | 37% |
| o_typhoon | 3 | 51 | 33% |
| o_angelechy | 1 | 55 | 33% |
| o_angelechy | 2 | 52 | 25% |
| o_angelechy | 3 | 52 | 19% |
