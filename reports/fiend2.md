# Step 1 calibration fiend2
2026-12-02T02:08:09.980Z · deck decks/final-br.ydk · 60 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 0 games gave no result, 1 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 21% of 479 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 6% with 240 games per version, 4% with 480, 3% with 960

## 2. How games ended
- LP: 945 (99%)
- judged at turn limit (board score): 12 (1%)
- undecided at turn limit: 2 (0%)
- Average game length: 3.9 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation 0.45):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 128 | 20% |
| 4–7 | 139 | 38% |
| 7–10 | 233 | 64% |
| 10–13 | 436 | 80% |
| 13–+ | 23 | 78% |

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
| o_toon | 72% | - |
| o_elfnote | 72% | - |
| o_typhoon | 51% | - |
| o_angelechy | 52% | - |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| decks/final-br.ydk | o_toon | first | 119 | 71% | 13.6 | 10.4 |
| decks/final-br.ydk | o_elfnote | first | 120 | 72% | 12.4 | 8.9 |
| decks/final-br.ydk | o_typhoon | first | 120 | 48% | 15.3 | 13.6 |
| decks/final-br.ydk | o_angelechy | first | 120 | 51% | 8.6 | 6.5 |
| decks/br-nofiend.ydk | o_toon | first | 120 | 73% | 13.8 | 10.9 |
| decks/br-nofiend.ydk | o_elfnote | first | 120 | 73% | 10.6 | 7.1 |
| decks/br-nofiend.ydk | o_typhoon | first | 120 | 54% | 13.9 | 12.1 |
| decks/br-nofiend.ydk | o_angelechy | first | 120 | 53% | 8.6 | 6.5 |
| **all** | **62%** | **-** |

Opponent's own turn-1 board when they go first: average NaN (for reference, your average going first: 8.6)

## Games with no result (first 3 error tails)


## Sample games to check by eye

**o_toon, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (LP, turn 6, LP -1000 / 7900)
- T1 guide line: 54/99 steps as written, then the search
- T1 you: board 8.2 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 6.3 vs 0.4 (theirs was 8.2), attacks 0, LP you 8000 / opp 8000
- T3 you: board 0.6 vs 6.3 (theirs was 6.3), attacks 1, LP you 8000 / opp 7900
- T4 opp: board 5.5 vs 0.6 (theirs was 0.6), attacks 3, LP you 1500 / opp 7900
- T5 you: board 0.8 vs 5.5 (theirs was 5.5), attacks 0, LP you 1500 / opp 7900
- T6 opp: board 7.5 vs 0.8 (theirs was 0.8), attacks 1, LP you -1000 / opp 7900

**o_elfnote, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (LP, turn 4, LP -1000 / 8000)
- T1 guide line: 31/99 steps as written, then the search
- T1 you: board 6.4 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 7.0 vs 0.1 (theirs was 6.4), attacks 1, LP you 5000 / opp 8000
- T3 you: board 0.8 vs 7.0 (theirs was 7.0), attacks 0, LP you 5000 / opp 8000
- T4 opp: board 9.0 vs 0.3 (theirs was 0.8), attacks 2, LP you -1000 / opp 8000

**o_typhoon, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → WIN (LP, turn 3, LP 6800 / -600)
- T1 guide line: 54/99 steps as written, then the search
- T1 you: board 8.2 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 8.5 vs 0.4 (theirs was 8.2), attacks 2, LP you 6800 / opp 8000
- T3 you: board 6.6 vs 0.0 (theirs was 8.5), attacks 3, LP you 6800 / opp -600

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
- 479 paired games · difference -2.7 pts · standard error 2.6 · not distinguishable from noise
- o_toon: -0.8 pts over 119
- o_elfnote: -0.8 pts over 120
- o_typhoon: -6.7 pts over 120
- o_angelechy: -2.5 pts over 120
