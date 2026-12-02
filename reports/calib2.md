# Step 1 calibration calib2
2026-12-01T03:57:59.774Z · deck decks/final-br.ydk · 40 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 1.5 min on each first turn · up to 10 turns · 2 games failed

## 1. Noise (same deal, only search randomness differs)
- Result flips on 27% of 478 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 6% with 240 games per version, 5% with 480, 3% with 960

## 2. How games ended
- LP: 880 (92%)
- undecided at turn limit: 16 (2%)
- judged at turn limit (board score): 59 (6%)
- game ended: 3 (0%)
- Average game length: 3.6 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation 0.23):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 77 | 40% |
| 4–7 | 124 | 63% |
| 7–10 | 161 | 71% |
| 10–13 | 117 | 70% |
| 13–+ | 1 | 100% |

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.12; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 73 | 80% |
| 4–7 | 241 | 90% |
| 7–10 | 116 | 82% |
| 10–13 | 45 | 59% |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_angelechy | 76% | 79% |
| o_artmage | 28% | 59% |
| o_elfnote | 56% | 87% |
| o_elfnote_am | 52% | 88% |
| o_toon | 86% | 93% |
| o_typhoon | 85% | 93% |
| **all** | **64%** | **83%** |

Opponent's own turn-1 board when they go first: average 6.2 (for reference, your average going first: 7.2)

## Sample games to check by eye

**o_angelechy, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (LP, turn 7, LP -900 / 5600)
- T1 you: board 0.3 vs 0.1 (theirs was 0.3), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 0.1 vs 0.3 (theirs was 0.3), attacks 0, LP you 8000 / opp 8000
- T3 you: board 3.4 vs 0.3 (theirs was 0.1), attacks 1, LP you 8000 / opp 5600
- T4 opp: board 0.3 vs 0.3 (theirs was 3.4), attacks 2, LP you 4000 / opp 5600
- T5 you: board 0.4 vs 0.3 (theirs was 0.3), attacks 0, LP you 4000 / opp 5600
- T6 opp: board 2.3 vs 0.4 (theirs was 0.4), attacks 1, LP you 3000 / opp 5600
- T7 you: board 1.0 vs 0.1 (theirs was 2.3), attacks 1, LP you -900 / opp 5600

**o_angelechy, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → WIN (LP, turn 6, LP 8000 / -1000)
- T1 opp: board 2.1 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.4 vs 0.1 (theirs was 2.1), attacks 1, LP you 8000 / opp 8000
- T3 opp: board 0.1 vs 0.4 (theirs was 0.4), attacks 0, LP you 8000 / opp 8000
- T4 you: board 1.5 vs 0.0 (theirs was 0.1), attacks 2, LP you 8000 / opp 4300
- T5 opp: board 2.0 vs 1.5 (theirs was 1.5), attacks 0, LP you 8000 / opp 4300
- T6 you: board 3.5 vs 0.0 (theirs was 2.0), attacks 2, LP you 8000 / opp -1000

**o_artmage, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (LP, turn 2, LP 0 / 8000)
- T1 you: board 1.5 vs 0.8 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 10.9 vs 0.3 (theirs was 1.5), attacks 4, LP you 0 / opp 8000

**o_artmage, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -500 / 8000)
- T1 opp: board 12.4 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.8 vs 12.4 (theirs was 12.4), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 12.5 vs 0.8 (theirs was 0.8), attacks 3, LP you -500 / opp 8000

**o_elfnote, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (LP, turn 3, LP -100 / 8000)
- T1 you: board 0.4 vs 0.4 (theirs was 0.4), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 8.1 vs 0.4 (theirs was 0.4), attacks 3, LP you 500 / opp 8000
- T3 you: board 3.3 vs 0.0 (theirs was 8.1), attacks 1, LP you -100 / opp 8000

**o_elfnote, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → undecided (turn limit, turn 3, LP 8000 / 8000)
- T1 opp: board 8.2 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 8.0 vs 0.1 (theirs was 8.2), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 0.3 vs 0.1 (theirs was 8.0), attacks 0, LP you 8000 / opp 8000
- T3: turn did not end

**o_elfnote_am, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (ahead at turn limit (-4.0), turn 2, LP 8000 / 8000)
- T1 you: board 1.5 vs 0.4 (theirs was 0.3), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 4.3 vs 0.3 (theirs was 1.5), attacks 0, LP you 8000 / opp 8000
- T2: turn did not end

**o_elfnote_am, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (ahead at turn limit (-2.9), turn 2, LP 8000 / 8000)
- T1 opp: board 6.2 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.8 vs 3.7 (theirs was 6.2), attacks 0, LP you 8000 / opp 8000
- T2: turn did not end

**o_toon, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (LP, turn 8, LP -800 / 7000)
- T1 you: board 1.1 vs 0.3 (theirs was 0.3), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 6.3 vs 0.4 (theirs was 1.1), attacks 2, LP you 5900 / opp 7000
- T3 you: board 0.6 vs 5.3 (theirs was 5.3), attacks 0, LP you 5900 / opp 7000
- T4 opp: board 6.2 vs 0.6 (theirs was 0.6), attacks 1, LP you 3500 / opp 7000
- T5 you: board 0.8 vs 6.2 (theirs was 6.2), attacks 0, LP you 3500 / opp 7000
- T6 opp: board 6.6 vs 0.8 (theirs was 0.8), attacks 2, LP you 1100 / opp 7000
- T7 you: board 0.9 vs 6.6 (theirs was 6.6), attacks 0, LP you 1100 / opp 7000
- T8 opp: board 6.8 vs 0.9 (theirs was 0.9), attacks 1, LP you -800 / opp 7000

**o_toon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (ahead at turn limit (-9.5), turn 8, LP 600 / 7000)
- T1 opp: board 4.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 7000
- T2 you: board 0.6 vs 0.8 (theirs was 3.1), attacks 0, LP you 8000 / opp 7000
- T3 opp: board 4.3 vs 0.6 (theirs was 0.6), attacks 1, LP you 5500 / opp 7000
- T4 you: board 0.8 vs 4.3 (theirs was 4.3), attacks 0, LP you 5500 / opp 7000
- T5 opp: board 5.3 vs 0.8 (theirs was 0.8), attacks 0, LP you 5500 / opp 7000
- T6 you: board 0.9 vs 5.3 (theirs was 5.3), attacks 0, LP you 5500 / opp 7000
- T7 opp: board 7.3 vs 0.9 (theirs was 0.9), attacks 2, LP you 600 / opp 7000
- T8 you: board 0.9 vs 7.3 (theirs was 7.3), attacks 0, LP you 600 / opp 7000
- T8: turn did not end

**o_typhoon, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (ahead at turn limit (-2.8), turn 2, LP 8000 / 8000)
- T1 you: board 1.5 vs 0.6 (theirs was 0.4), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 3.0 vs 0.3 (theirs was 1.5), attacks 0, LP you 8000 / opp 8000
- T2: turn did not end

**o_typhoon, you second, hand ** → LOSS (game ended, turn 1, LP 8000 / 8000)

