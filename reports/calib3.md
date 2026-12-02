# Step 1 calibration calib3
2026-12-01T14:17:14.923Z · deck decks/final-br.ydk · 40 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 0 games failed

## 1. Noise (same deal, only search randomness differs)
- Result flips on 21% of 160 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 5% with 240 games per version, 4% with 480, 3% with 960

## 2. How games ended
- judged at turn limit (board score): 30 (9%)
- LP: 278 (87%)
- game ended: 1 (0%)
- undecided at turn limit: 11 (3%)
- Average game length: 3.0 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation -):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 0 | - |
| 7–10 | 0 | - |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.19; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 319 | 84% |
| 7–10 | 0 | - |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | - | 77% |
| o_elfnote | - | 91% |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| 2.6 | o_toon | second | 80 | 70% | 10.7 | 6.7 |
| 2.6 | o_elfnote | second | 80 | 88% | 7.7 | 4.6 |
| 3 | o_toon | second | 80 | 84% | 7.3 | 4.7 |
| 3 | o_elfnote | second | 80 | 94% | 7.3 | 4.4 |
| **all** | **-** | **84%** |

Opponent's own turn-1 board when they go first: average 5.1 (for reference, your average going first: NaN)

## Sample games to check by eye

**o_toon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → WIN (ahead at turn limit (5.3), turn 2, LP 8000 / 8000)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 5.3 vs 0.0 (theirs was 5.3), attacks 0, LP you 8000 / opp 8000
- T2: turn did not end

**o_elfnote, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → WIN (LP, turn 4, LP 200 / -2200)
- T1 opp: board 5.0 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 5.0 (theirs was 5.0), attacks 1, LP you 5000 / opp 8000
- T3 opp: board 7.0 vs 0.6 (theirs was 0.6), attacks 4, LP you 200 / opp 8000
- T4 you: board 9.4 vs 0.0 (theirs was 7.0), attacks 4, LP you 200 / opp -2200
