# Step 1 calibration opp1 — PARTIAL, 298 of 960 games so far
2026-12-03T00:17:22.048Z · deck decks/final-br.ydk · 60 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 0 games gave no result, 2 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 13% of 145 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 5% with 240 games per version, 3% with 480, 2% with 960

## 2. How games ended
- LP: 294 (99%)
- game ended: 1 (0%)
- judged at turn limit (board score): 3 (1%)
- Average game length: 3.8 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation -):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 0 | - |
| 7–10 | 0 | - |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.22; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 53 | 89% |
| 4–7 | 135 | 88% |
| 7–10 | 101 | 68% |
| 10–13 | 8 | 50% |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | - | 91% |
| o_elfnote | - | 87% |
| o_typhoon | - | 90% |
| o_angelechy | - | 53% |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| 2.6 | o_toon | second | 37 | 84% | 21.2 | 18.7 |
| 2.6 | o_elfnote | second | 38 | 84% | 16.3 | 15.2 |
| 2.6 | o_typhoon | second | 35 | 86% | 13.7 | 12.7 |
| 2.6 | o_angelechy | second | 38 | 42% | 14.0 | 12.8 |
| 3 | o_toon | second | 40 | 98% | 14.3 | 12.8 |
| 3 | o_elfnote | second | 38 | 89% | 15.6 | 14.7 |
| 3 | o_typhoon | second | 36 | 94% | 11.0 | 10.1 |
| 3 | o_angelechy | second | 36 | 64% | 11.1 | 10.6 |
| **all** | **-** | **80%** |

Opponent's own turn-1 board when they go first: average 5.7 (for reference, your average going first: NaN)

## Games with no result (first 3 error tails)


## Sample games to check by eye

**o_toon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → WIN (LP, turn 4, LP 8000 / -1000)
- T1 opponent line: 2/2 steps as written, then the search
- T1 opp: board 1.0 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 1.0 (theirs was 1.0), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 2.0 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T4 you: board 0.7 vs 0.0 (theirs was 2.0), attacks 1, LP you 8000 / opp -1000

**o_elfnote, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → WIN (LP, turn 2, LP 8000 / -1000)
- T1 opponent line: 14/107 steps as written, then the search
- T1 opp: board 4.0 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 5.6 vs 0.0 (theirs was 4.0), attacks 1, LP you 8000 / opp -1000

**o_typhoon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 7, LP -900 / 7100)
- T1 opponent line: 2/2 steps as written, then the search
- T1 opp: board 1.5 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 1.5 (theirs was 1.5), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 3.0 vs 0.6 (theirs was 0.6), attacks 2, LP you 5000 / opp 8000
- T4 you: board 0.8 vs 3.0 (theirs was 3.0), attacks 0, LP you 5000 / opp 8000
- T5 opp: board 3.0 vs 0.8 (theirs was 0.8), attacks 2, LP you 2000 / opp 8000
- T6 you: board 0.3 vs 0.0 (theirs was 3.0), attacks 1, LP you 2000 / opp 7100
- T7 opp: board 3.0 vs 0.3 (theirs was 0.3), attacks 1, LP you -900 / opp 7100

**o_angelechy, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP 0 / 8000)
- T1 opponent line: 32/67 steps as written, then the search
- T1 opp: board 7.0 vs 0.6 (theirs was 0.6), attacks 0, LP you 7000 / opp 8000
- T2 you: board 0.8 vs 7.0 (theirs was 7.0), attacks 0, LP you 7000 / opp 8000
- T3 opp: board 7.0 vs 0.8 (theirs was 0.8), attacks 3, LP you 0 / opp 8000

## Paired comparison: 2.6 minus 3
- 144 paired games · difference -12.5 pts · standard error 3.8 · REAL difference (over 2 SE)
- o_toon: -13.5 pts over 37
- o_elfnote: -2.7 pts over 37
- o_typhoon: -8.8 pts over 34
- o_angelechy: -25.0 pts over 36
