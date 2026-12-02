# Step 1 calibration sp1 — PARTIAL, 1266 of 1280 games so far
2026-12-02T22:19:24.676Z · deck decks/final-br.ydk · 40 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 6 games gave no result, 8 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 28% of 626 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 7% with 240 games per version, 5% with 480, 3% with 960

## 2. How games ended
- LP: 1240 (98%)
- judged at turn limit (board score): 21 (2%)
- undecided at turn limit: 5 (0%)
- Average game length: 4.3 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation 0.49):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 191 | 35% |
| 4–7 | 176 | 66% |
| 7–10 | 156 | 83% |
| 10–13 | 112 | 96% |
| 13–+ | 1 | 100% |

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.01; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 524 | 57% |
| 7–10 | 106 | 53% |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | 79% | 58% |
| o_elfnote | 58% | 48% |
| o_typhoon | 81% | 65% |
| o_angelechy | 48% | 54% |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| cand | o_toon | second | 80 | 65% | 18.8 | 15.1 |
| cand | o_toon | first | 79 | 80% | 14.6 | 12.2 |
| cand | o_elfnote | second | 80 | 48% | 18.4 | 14.8 |
| cand | o_elfnote | first | 80 | 66% | 17.7 | 14.7 |
| cand | o_typhoon | second | 80 | 65% | 12.5 | 10.9 |
| cand | o_typhoon | first | 79 | 76% | 14.7 | 13.1 |
| cand | o_angelechy | second | 80 | 60% | 9.7 | 7.0 |
| cand | o_angelechy | first | 80 | 51% | 12.2 | 9.3 |
| best | o_toon | second | 79 | 51% | 18.1 | 14.8 |
| best | o_toon | first | 78 | 77% | 16.0 | 13.3 |
| best | o_elfnote | second | 76 | 49% | 17.2 | 13.4 |
| best | o_elfnote | first | 80 | 50% | 17.1 | 14.1 |
| best | o_typhoon | second | 77 | 65% | 13.0 | 11.5 |
| best | o_typhoon | first | 80 | 86% | 12.4 | 10.9 |
| best | o_angelechy | second | 78 | 49% | 10.5 | 7.7 |
| best | o_angelechy | first | 80 | 45% | 11.7 | 8.9 |
| **all** | **66%** | **57%** |

Opponent's own turn-1 board when they go first: average 5.9 (for reference, your average going first: 6.2)

## Games with no result (first 3 error tails)
- empty output
- empty output
- empty output

## Sample games to check by eye

**o_toon, you first, hand Artmage Finmel, Medius the Pure, Artmage Vandalism -Assault-, Small World, Magician of Dark Chaos - Black Chaos** → WIN (LP, turn 3, LP 8000 / -300)
- T1 guide line: 29/103 steps as written, then the search
- T1 you: board 7.4 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 0.0 vs 7.4 (theirs was 7.4), attacks 0, LP you 8000 / opp 8000
- T3 you: board 10.6 vs 0.0 (theirs was 0.0), attacks 3, LP you 8000 / opp -300

**o_toon, you second, hand Artmage Finmel, Medius the Pure, Artmage Vandalism -Assault-, Small World, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract** → WIN (LP, turn 10, LP 3750 / -1350)
- T1 opp: board 5.3 vs 0.8 (theirs was 0.8), attacks 0, LP you 8000 / opp 8000
- T2 you: board 1.4 vs 2.8 (theirs was 5.3), attacks 1, LP you 8000 / opp 7200
- T3 opp: board 3.0 vs 0.8 (theirs was 1.4), attacks 3, LP you 7050 / opp 7200
- T4 you: board 0.1 vs 2.0 (theirs was 3.0), attacks 3, LP you 7050 / opp 3250
- T5 opp: board 4.5 vs 0.3 (theirs was 0.1), attacks 2, LP you 5350 / opp 3250
- T6 you: board 2.9 vs 3.5 (theirs was 4.5), attacks 0, LP you 5350 / opp 3250
- T7 opp: board 4.5 vs 0.3 (theirs was 2.9), attacks 2, LP you 4250 / opp 3250
- T8 you: board 0.1 vs 0.5 (theirs was 4.5), attacks 0, LP you 3750 / opp 3250
- T9 opp: board 2.3 vs 0.1 (theirs was 0.1), attacks 0, LP you 3750 / opp 2250
- T10 you: board 0.0 vs 0.5 (theirs was 0.8), attacks 2, LP you 3750 / opp -1350

**o_elfnote, you first, hand Artmage Finmel, Medius the Pure, Artmage Vandalism -Assault-, Small World, Magician of Dark Chaos - Black Chaos** → LOSS (LP, turn 2, LP -100 / 8000)
- T1 guide line: 21/103 steps as written, then the search
- T1 you: board 5.2 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 1.0 vs 0.5 (theirs was 5.2), attacks 3, LP you -100 / opp 8000

**o_elfnote, you second, hand Artmage Finmel, Medius the Pure, Artmage Vandalism -Assault-, Small World, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract** → LOSS (LP, turn 5, LP -2400 / 8000)
- T1 opp: board 6.5 vs 0.8 (theirs was 0.8), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.1 vs 7.5 (theirs was 6.5), attacks 1, LP you 6800 / opp 8000
- T3 opp: board 6.0 vs 0.3 (theirs was 0.3), attacks 3, LP you 100 / opp 8000
- T4 you: board 0.4 vs 6.0 (theirs was 6.0), attacks 0, LP you 100 / opp 8000
- T5 opp: board 6.0 vs 0.4 (theirs was 0.4), attacks 1, LP you -2400 / opp 8000

**o_typhoon, you first, hand Artmage Finmel, Medius the Pure, Artmage Vandalism -Assault-, Small World, Magician of Dark Chaos - Black Chaos** → WIN (LP, turn 3, LP 6000 / -800)
- T1 guide line: 62/103 steps as written, then the search
- T1 you: board 6.8 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 2.8 vs 2.3 (theirs was 6.8), attacks 1, LP you 6000 / opp 8000
- T3 you: board 4.2 vs 0.0 (theirs was 2.8), attacks 3, LP you 6000 / opp -800

**o_typhoon, you second, hand Artmage Finmel, Medius the Pure, Artmage Vandalism -Assault-, Small World, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract** → WIN (LP, turn 4, LP 1300 / -4700)
- T1 opp: board 5.3 vs 0.8 (theirs was 0.8), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.9 vs 3.8 (theirs was 5.3), attacks 2, LP you 8000 / opp 4300
- T3 opp: board 3.1 vs 0.9 (theirs was 0.9), attacks 4, LP you 1300 / opp 4300
- T4 you: board 5.3 vs 0.0 (theirs was 3.1), attacks 1, LP you 1300 / opp -4700

**o_angelechy, you first, hand Artmage Finmel, Medius the Pure, Artmage Vandalism -Assault-, Small World, Magician of Dark Chaos - Black Chaos** → LOSS (LP, turn 2, LP -2000 / 8000)
- T1 guide line: 62/103 steps as written, then the search
- T1 you: board 7.7 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 6.0 vs 2.6 (theirs was 7.7), attacks 2, LP you -2000 / opp 8000

**o_angelechy, you second, hand Artmage Finmel, Medius the Pure, Artmage Vandalism -Assault-, Small World, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract** → WIN (LP, turn 6, LP 6000 / -200)
- T1 opp: board 7.9 vs 0.8 (theirs was 0.8), attacks 0, LP you 8000 / opp 8000
- T2 you: board 3.9 vs 0.0 (theirs was 7.9), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 4.0 vs 0.7 (theirs was 3.9), attacks 2, LP you 6000 / opp 8000
- T4 you: board 0.5 vs 4.0 (theirs was 4.0), attacks 3, LP you 6000 / opp 4500
- T5 opp: board 2.0 vs 0.5 (theirs was 0.5), attacks 0, LP you 6000 / opp 4500
- T6 you: board 0.0 vs 2.0 (theirs was 2.0), attacks 2, LP you 6000 / opp -200

## Paired comparison: cand minus best
- 626 paired games · difference 5.5 pts · standard error 2.1 · REAL difference (over 2 SE)
- o_toon: 9.0 pts over 156
- o_elfnote: 8.7 pts over 156
- o_typhoon: -4.5 pts over 156
- o_angelechy: 8.9 pts over 158

## By opponent board variant
| opponent | board | games | your win rate |
|---|---|---|---|
| o_toon | 1 | 109 | 62% |
| o_toon | 2 | 103 | 67% |
| o_toon | 3 | 104 | 76% |
| o_elfnote | 1 | 109 | 41% |
| o_elfnote | 2 | 103 | 70% |
| o_elfnote | 3 | 104 | 50% |
| o_typhoon | 1 | 110 | 61% |
| o_typhoon | 2 | 104 | 78% |
| o_typhoon | 3 | 102 | 81% |
| o_angelechy | 1 | 111 | 47% |
| o_angelechy | 2 | 104 | 56% |
| o_angelechy | 3 | 103 | 51% |
