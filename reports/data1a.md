# Step 1 calibration data1a
2026-12-02T07:24:30.846Z · deck decks/final-br.ydk · 60 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 1 games gave no result, 2 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 21% of 477 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 6% with 240 games per version, 4% with 480, 3% with 960

## 2. How games ended
- LP: 941 (98%)
- judged at turn limit (board score): 15 (2%)
- undecided at turn limit: 1 (0%)
- Average game length: 4.0 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation 0.46):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 133 | 14% |
| 4–7 | 153 | 41% |
| 7–10 | 242 | 67% |
| 10–13 | 406 | 78% |
| 13–+ | 23 | 87% |

Going second — the opponent's turn-1 board score vs your win rate (correlation -; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 0 | - |
| 7–10 | 0 | - |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | 70% | - |
| o_elfnote | 71% | - |
| o_typhoon | 47% | - |
| o_angelechy | 53% | - |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| decks/final-br.ydk | o_toon | first | 118 | 72% | 13.6 | 10.5 |
| decks/final-br.ydk | o_elfnote | first | 120 | 72% | 12.5 | 9.0 |
| decks/final-br.ydk | o_typhoon | first | 120 | 43% | 15.3 | 13.6 |
| decks/final-br.ydk | o_angelechy | first | 119 | 49% | 8.9 | 6.8 |
| decks/br-nofiend.ydk | o_toon | first | 120 | 69% | 14.1 | 11.3 |
| decks/br-nofiend.ydk | o_elfnote | first | 120 | 71% | 11.1 | 7.6 |
| decks/br-nofiend.ydk | o_typhoon | first | 120 | 51% | 14.5 | 12.9 |
| decks/br-nofiend.ydk | o_angelechy | first | 120 | 57% | 8.4 | 6.3 |
| **all** | **60%** | **-** |

Opponent's own turn-1 board when they go first: average NaN (for reference, your average going first: 8.4)

## Games with no result (first 3 error tails)
- empty output

## Sample games to check by eye

**o_toon, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → WIN (LP, turn 5, LP 8000 / -2750)
- T1 guide line: 54/99 steps as written, then the search
- T1 you: board 8.2 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 6.0 vs 0.4 (theirs was 8.2), attacks 0, LP you 8000 / opp 8000
- T3 you: board 5.7 vs 4.5 (theirs was 6.0), attacks 5, LP you 8000 / opp 1950
- T4 opp: board 4.5 vs 0.5 (theirs was 5.7), attacks 0, LP you 8000 / opp 1950
- T5 you: board 0.7 vs 4.5 (theirs was 4.5), attacks 3, LP you 8000 / opp -2750

**o_elfnote, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → WIN (LP, turn 5, LP 5900 / -250)
- T1 guide line: 31/99 steps as written, then the search
- T1 you: board 8.8 vs 0.5 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 8.0 vs 0.1 (theirs was 8.8), attacks 1, LP you 7800 / opp 8000
- T3 you: board 0.5 vs 8.0 (theirs was 8.0), attacks 3, LP you 7800 / opp 3050
- T4 opp: board 5.0 vs 0.1 (theirs was 0.7), attacks 1, LP you 5900 / opp 3050
- T5 you: board 1.0 vs 0.0 (theirs was 5.0), attacks 1, LP you 5900 / opp -250

**o_typhoon, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → WIN (LP, turn 3, LP 7300 / -1400)
- T1 guide line: 54/99 steps as written, then the search
- T1 you: board 8.2 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 9.7 vs 0.4 (theirs was 8.2), attacks 2, LP you 7300 / opp 8000
- T3 you: board 2.0 vs 0.0 (theirs was 9.7), attacks 3, LP you 7300 / opp -1400

**o_angelechy, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (LP, turn 8, LP 0 / 5400)
- T1 guide line: 36/99 steps as written, then the search
- T1 you: board 1.3 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 8.0 vs 1.3 (theirs was 1.3), attacks 1, LP you 6800 / opp 8000
- T3 you: board 1.8 vs 8.0 (theirs was 8.0), attacks 1, LP you 6800 / opp 6700
- T4 opp: board 7.7 vs 1.2 (theirs was 1.8), attacks 3, LP you 3300 / opp 6700
- T5 you: board 1.3 vs 7.7 (theirs was 7.7), attacks 1, LP you 3300 / opp 5400
- T6 opp: board 6.7 vs 1.3 (theirs was 1.3), attacks 2, LP you 3000 / opp 5400
- T7 you: board 0.8 vs 6.7 (theirs was 6.7), attacks 0, LP you 3000 / opp 5400
- T8 opp: board 7.2 vs 0.8 (theirs was 0.8), attacks 1, LP you 0 / opp 5400

## Paired comparison: decks/final-br.ydk minus decks/br-nofiend.ydk
- 477 paired games · difference -3.0 pts · standard error 2.8 · not distinguishable from noise
- o_toon: 3.8 pts over 118
- o_elfnote: 0.8 pts over 120
- o_typhoon: -7.5 pts over 120
- o_angelechy: -9.2 pts over 119
