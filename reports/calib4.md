# Step 1 calibration calib4
2026-12-01T15:24:31.496Z · deck decks/final-br.ydk · 40 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 0 games gave no result, 67 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 27% of 106 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 7% with 240 games per version, 5% with 480, 3% with 960

## 2. How games ended
- LP: 248 (98%)
- judged at turn limit (board score): 5 (2%)
- Average game length: 4.2 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation -):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 0 | - |
| 7–10 | 0 | - |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.17; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 253 | 62% |
| 7–10 | 0 | - |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | - | 53% |
| o_elfnote | - | 70% |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| 2.6 | o_toon | second | 53 | 26% | 18.4 | 15.6 |
| 2.6 | o_elfnote | second | 61 | 54% | 9.8 | 7.0 |
| 3 | o_toon | second | 67 | 75% | 9.4 | 7.1 |
| 3 | o_elfnote | second | 72 | 83% | 5.8 | 3.3 |
| **all** | **-** | **62%** |

Opponent's own turn-1 board when they go first: average 5.1 (for reference, your average going first: NaN)

## Games with no result (first 3 error tails)


## Sample games to check by eye

**o_toon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 5, LP -1500 / 8000)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 5.3 (theirs was 5.3), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 8.0 vs 0.6 (theirs was 0.6), attacks 2, LP you 4500 / opp 8000
- T4 you: board 0.8 vs 8.0 (theirs was 8.0), attacks 0, LP you 4500 / opp 8000
- T5 opp: board 8.5 vs 0.8 (theirs was 0.8), attacks 4, LP you -1500 / opp 8000

**o_elfnote, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → WIN (LP, turn 2, LP 8000 / -2300)
- T1 opp: board 5.0 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 7.2 vs 0.0 (theirs was 5.0), attacks 4, LP you 8000 / opp -2300
