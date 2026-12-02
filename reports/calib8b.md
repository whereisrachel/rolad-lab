# Step 1 calibration calib8b
2026-12-01T21:36:32.217Z · deck decks/final-br.ydk · 30 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 0 games gave no result, 2 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 28% of 238 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 7% with 240 games per version, 5% with 480, 3% with 960

## 2. How games ended
- undecided at turn limit: 1 (0%)
- LP: 462 (97%)
- judged at turn limit (board score): 15 (3%)
- Average game length: 4.4 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation 0.44):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 107 | 26% |
| 4–7 | 113 | 44% |
| 7–10 | 138 | 61% |
| 10–13 | 119 | 85% |
| 13–+ | 1 | 100% |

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
| o_toon | 57% | - |
| o_elfnote | 66% | - |
| o_typhoon | 50% | - |
| o_angelechy | 47% | - |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| line | o_toon | first | 60 | 68% | 12.8 | 10.2 |
| line | o_elfnote | first | 60 | 77% | 9.5 | 6.6 |
| line | o_typhoon | first | 60 | 57% | 14.3 | 12.6 |
| line | o_angelechy | first | 60 | 65% | 6.5 | 4.7 |
| search | o_toon | first | 60 | 47% | 16.9 | 14.0 |
| search | o_elfnote | first | 59 | 56% | 15.1 | 12.2 |
| search | o_typhoon | first | 59 | 44% | 14.8 | 13.1 |
| search | o_angelechy | first | 60 | 28% | 11.7 | 9.7 |
| **all** | **55%** | **-** |

Opponent's own turn-1 board when they go first: average NaN (for reference, your average going first: 7.0)

## Games with no result (first 3 error tails)


## Sample games to check by eye

**o_toon, you first, hand Ars Magna - "Citrinitas", Vidolium the Unstable Power Patron of Unity, Fiendsmith's Tract, Mind Shuffle, Fabled Lurrie** → undecided (turn limit, turn 11, LP 5800 / 4550)
- T1 guide line: 38/69 steps as written, then the search
- T1 you: board 5.0 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 5.5 vs 0.4 (theirs was 5.0), attacks 1, LP you 6900 / opp 8000
- T3 you: board 0.5 vs 5.5 (theirs was 5.5), attacks 1, LP you 6900 / opp 7900
- T4 opp: board 3.5 vs 0.5 (theirs was 0.5), attacks 0, LP you 6900 / opp 7900
- T5 you: board 3.6 vs 2.0 (theirs was 3.5), attacks 2, LP you 6900 / opp 4650
- T6 opp: board 2.0 vs 0.3 (theirs was 3.6), attacks 0, LP you 6900 / opp 4650
- T7 you: board 1.0 vs 0.0 (theirs was 2.0), attacks 0, LP you 6900 / opp 4650
- T8 opp: board 3.0 vs 0.4 (theirs was 1.0), attacks 1, LP you 5800 / opp 4650
- T9 you: board 0.4 vs 3.0 (theirs was 3.0), attacks 1, LP you 5800 / opp 4550
- T10 opp: board 1.5 vs 0.4 (theirs was 0.4), attacks 0, LP you 5800 / opp 4550

**o_elfnote, you first, hand Ars Magna - "Citrinitas", Vidolium the Unstable Power Patron of Unity, Fiendsmith's Tract, Mind Shuffle, Fabled Lurrie** → LOSS (LP, turn 4, LP -2050 / 7700)
- T1 guide line: 27/69 steps as written, then the search
- T1 you: board 10.1 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 6.0 vs 0.6 (theirs was 10.1), attacks 4, LP you 650 / opp 8000
- T3 you: board 0.8 vs 6.0 (theirs was 6.0), attacks 1, LP you 650 / opp 7700
- T4 opp: board 7.5 vs 0.8 (theirs was 0.8), attacks 2, LP you -2050 / opp 7700

**o_typhoon, you first, hand Ars Magna - "Citrinitas", Vidolium the Unstable Power Patron of Unity, Fiendsmith's Tract, Mind Shuffle, Fabled Lurrie** → WIN (LP, turn 3, LP 7500 / -1200)
- T1 guide line: 38/69 steps as written, then the search
- T1 you: board 10.2 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 4.0 vs 0.3 (theirs was 10.2), attacks 1, LP you 7500 / opp 8000
- T3 you: board 5.7 vs 0.0 (theirs was 4.0), attacks 4, LP you 7500 / opp -1200

**o_angelechy, you first, hand Ars Magna - "Citrinitas", Vidolium the Unstable Power Patron of Unity, Fiendsmith's Tract, Mind Shuffle, Fabled Lurrie** → LOSS (LP, turn 4, LP -1400 / 8000)
- T1 guide line: 16/69 steps as written, then the search
- T1 you: board 0.9 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 4.5 vs 0.4 (theirs was 0.9), attacks 2, LP you 1800 / opp 8000
- T3 you: board 0.5 vs 4.5 (theirs was 4.5), attacks 0, LP you 1800 / opp 8000
- T4 opp: board 4.5 vs 0.5 (theirs was 0.5), attacks 1, LP you -1400 / opp 8000

## Paired comparison: line minus search
- 238 paired games · difference 22.9 pts · standard error 4.1 · REAL difference (over 2 SE)
- o_toon: 20.8 pts over 60
- o_elfnote: 20.3 pts over 59
- o_typhoon: 13.6 pts over 59
- o_angelechy: 36.7 pts over 60
