# Step 1 calibration calib7
2026-12-01T20:09:55.229Z · deck decks/final-br.ydk · 40 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 3 games gave no result, 3 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 30% of 314 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 7% with 240 games per version, 5% with 480, 3% with 960

## 2. How games ended
- LP: 588 (93%)
- judged at turn limit (board score): 43 (7%)
- undecided at turn limit: 3 (0%)
- Average game length: 5.2 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation 0.39):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 133 | 27% |
| 4–7 | 122 | 46% |
| 7–10 | 199 | 63% |
| 10–13 | 178 | 79% |
| 13–+ | 2 | 100% |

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
| o_toon | 56% | - |
| o_elfnote | 80% | - |
| o_typhoon | 51% | - |
| o_angelechy | 41% | - |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| line | o_toon | first | 80 | 61% | 14.0 | 11.0 |
| line | o_elfnote | first | 78 | 91% | 10.2 | 6.7 |
| line | o_typhoon | first | 79 | 49% | 17.2 | 15.3 |
| line | o_angelechy | first | 80 | 56% | 8.4 | 6.2 |
| search | o_toon | first | 79 | 52% | 17.4 | 14.2 |
| search | o_elfnote | first | 79 | 70% | 17.5 | 13.9 |
| search | o_typhoon | first | 79 | 52% | 16.7 | 14.9 |
| search | o_angelechy | first | 80 | 25% | 12.8 | 10.6 |
| **all** | **57%** | **-** |

Opponent's own turn-1 board when they go first: average NaN (for reference, your average going first: 7.3)

## Games with no result (first 3 error tails)
- empty output
- empty output
- empty output

## Sample games to check by eye

**o_toon, you first, hand Ars Magna - "Citrinitas", Vidolium the Unstable Power Patron of Unity, Fiendsmith's Tract, Mind Shuffle, Fabled Lurrie** → WIN (LP, turn 7, LP 6900 / -1050)
- T1 guide line: 38/69 steps as written, then the search
- T1 you: board 9.6 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 4.5 vs 0.4 (theirs was 9.6), attacks 1, LP you 6900 / opp 8000
- T3 you: board 1.6 vs 4.5 (theirs was 4.5), attacks 2, LP you 6900 / opp 5500
- T4 opp: board 3.5 vs 0.5 (theirs was 1.6), attacks 0, LP you 6900 / opp 5500
- T5 you: board 4.8 vs 0.5 (theirs was 3.5), attacks 2, LP you 6900 / opp 1750
- T6 opp: board 0.5 vs 4.8 (theirs was 4.8), attacks 0, LP you 6900 / opp 1750
- T7 you: board 6.5 vs 0.0 (theirs was 0.5), attacks 1, LP you 6900 / opp -1050

**o_elfnote, you first, hand Ars Magna - "Citrinitas", Vidolium the Unstable Power Patron of Unity, Fiendsmith's Tract, Mind Shuffle, Fabled Lurrie** → LOSS (LP, turn 6, LP -300 / 6200)
- T1 guide line: 27/69 steps as written, then the search
- T1 you: board 10.1 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 7.0 vs 0.1 (theirs was 10.1), attacks 5, LP you 3200 / opp 8000
- T3 you: board 0.8 vs 7.0 (theirs was 7.0), attacks 1, LP you 3200 / opp 6200
- T4 opp: board 8.5 vs 0.1 (theirs was 0.8), attacks 2, LP you 2700 / opp 6200
- T5 you: board 0.3 vs 8.5 (theirs was 8.5), attacks 0, LP you 2700 / opp 6200
- T6 opp: board 9.5 vs 0.3 (theirs was 0.3), attacks 1, LP you -300 / opp 6200

**o_typhoon, you first, hand Ars Magna - "Citrinitas", Vidolium the Unstable Power Patron of Unity, Fiendsmith's Tract, Mind Shuffle, Fabled Lurrie** → WIN (LP, turn 9, LP 5700 / 0)
- T1 guide line: 38/69 steps as written, then the search
- T1 you: board 10.2 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 5.8 vs 0.3 (theirs was 10.2), attacks 1, LP you 7500 / opp 8000
- T3 you: board 0.1 vs 1.0 (theirs was 5.8), attacks 1, LP you 7500 / opp 7100
- T4 opp: board 5.0 vs 0.1 (theirs was 0.1), attacks 2, LP you 6600 / opp 7100
- T5 you: board 3.4 vs 2.0 (theirs was 5.0), attacks 3, LP you 6600 / opp 3300
- T6 opp: board 1.5 vs 0.7 (theirs was 3.4), attacks 1, LP you 5700 / opp 3300
- T7 you: board 4.7 vs 0.0 (theirs was 1.5), attacks 0, LP you 5700 / opp 3300
- T8 opp: board 0.0 vs 4.7 (theirs was 4.7), attacks 0, LP you 5700 / opp 3300
- T9 you: board 4.8 vs 0.0 (theirs was 0.0), attacks 1, LP you 5700 / opp 0

**o_angelechy, you first, hand Ars Magna - "Citrinitas", Vidolium the Unstable Power Patron of Unity, Fiendsmith's Tract, Mind Shuffle, Fabled Lurrie** → LOSS (ahead at turn limit (-4.7), turn 11, LP 5000 / 3200)
- T1 guide line: 16/69 steps as written, then the search
- T1 you: board 0.9 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 8.7 vs 0.3 (theirs was 0.9), attacks 1, LP you 5500 / opp 8000
- T3 you: board 1.0 vs 8.7 (theirs was 8.7), attacks 1, LP you 5500 / opp 7900
- T4 opp: board 7.7 vs 1.0 (theirs was 1.0), attacks 0, LP you 5500 / opp 7900
- T5 you: board 1.1 vs 7.7 (theirs was 7.7), attacks 1, LP you 5500 / opp 6300
- T6 opp: board 7.2 vs 0.6 (theirs was 1.1), attacks 0, LP you 5000 / opp 6300
- T7 you: board 1.3 vs 7.2 (theirs was 7.2), attacks 1, LP you 5000 / opp 4800
- T8 opp: board 7.2 vs 1.3 (theirs was 1.3), attacks 0, LP you 5000 / opp 4800
- T9 you: board 1.4 vs 7.2 (theirs was 7.2), attacks 1, LP you 5000 / opp 3200
- T10 opp: board 7.2 vs 1.4 (theirs was 1.4), attacks 0, LP you 5000 / opp 3200

## Paired comparison: line minus search
- 314 paired games · difference 14.2 pts · standard error 3.4 · REAL difference (over 2 SE)
- o_toon: 8.2 pts over 79
- o_elfnote: 20.8 pts over 77
- o_typhoon: -3.8 pts over 78
- o_angelechy: 31.3 pts over 80
