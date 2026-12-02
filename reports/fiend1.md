# Step 1 calibration fiend1
2026-12-01T23:16:45.135Z · deck decks/final-br.ydk · 60 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 2 games gave no result, 10 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 33% of 468 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 7% with 240 games per version, 5% with 480, 4% with 960

## 2. How games ended
- game ended: 3 (0%)
- LP: 934 (99%)
- undecided at turn limit: 1 (0%)
- judged at turn limit (board score): 10 (1%)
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

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.03; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 785 | 49% |
| 7–10 | 160 | 38% |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | - | 47% |
| o_elfnote | - | 53% |
| o_typhoon | - | 48% |
| o_angelechy | - | 39% |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| decks/final-br.ydk | o_toon | second | 119 | 47% | 15.9 | 13.0 |
| decks/final-br.ydk | o_elfnote | second | 118 | 47% | 11.7 | 8.7 |
| decks/final-br.ydk | o_typhoon | second | 118 | 43% | 10.3 | 8.7 |
| decks/final-br.ydk | o_angelechy | second | 119 | 42% | 9.7 | 7.5 |
| decks/br-nofiend.ydk | o_toon | second | 118 | 46% | 15.6 | 12.4 |
| decks/br-nofiend.ydk | o_elfnote | second | 118 | 60% | 12.2 | 8.8 |
| decks/br-nofiend.ydk | o_typhoon | second | 118 | 53% | 10.0 | 8.4 |
| decks/br-nofiend.ydk | o_angelechy | second | 120 | 37% | 9.1 | 6.7 |
| **all** | **-** | **47%** |

Opponent's own turn-1 board when they go first: average 5.9 (for reference, your average going first: NaN)

## Games with no result (first 3 error tails)
- empty output
- empty output

## Sample games to check by eye

**o_toon, you second, hand ** → LOSS (game ended, turn 1, LP 8000 / 8000)


**o_elfnote, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -100 / 8000)
- T1 opp: board 6.5 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.9 vs 6.5 (theirs was 6.5), attacks 1, LP you 7400 / opp 8000
- T3 opp: board 7.5 vs 0.4 (theirs was 0.4), attacks 3, LP you -100 / opp 8000

**o_typhoon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -300 / 7700)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.3 vs 5.3 (theirs was 5.3), attacks 1, LP you 8000 / opp 7700
- T3 opp: board 9.3 vs 0.3 (theirs was 0.3), attacks 4, LP you -300 / opp 7700

**o_angelechy, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -1700 / 8000)
- T1 opp: board 7.9 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 7.9 (theirs was 7.9), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 9.9 vs 0.6 (theirs was 0.6), attacks 3, LP you -1700 / opp 8000

## Paired comparison: decks/final-br.ydk minus decks/br-nofiend.ydk
- 468 paired games · difference -4.0 pts · standard error 2.8 · not distinguishable from noise
- o_toon: 1.3 pts over 117
- o_elfnote: -12.1 pts over 116
- o_typhoon: -11.2 pts over 116
- o_angelechy: 5.9 pts over 119

## By opponent board variant
| opponent | board | games | your win rate |
|---|---|---|---|
| o_toon | 1 | 80 | 38% |
| o_toon | 2 | 78 | 32% |
| o_toon | 3 | 79 | 70% |
| o_elfnote | 1 | 78 | 55% |
| o_elfnote | 2 | 80 | 68% |
| o_elfnote | 3 | 78 | 37% |
| o_typhoon | 1 | 80 | 29% |
| o_typhoon | 2 | 79 | 53% |
| o_typhoon | 3 | 77 | 64% |
| o_angelechy | 1 | 80 | 41% |
| o_angelechy | 2 | 79 | 42% |
| o_angelechy | 3 | 80 | 35% |
