# Step 1 calibration calib8a
2026-12-01T21:23:48.720Z · deck decks/final-br.ydk · 30 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 1 games gave no result, 4 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 30% of 235 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 7% with 240 games per version, 5% with 480, 4% with 960

## 2. How games ended
- LP: 471 (99%)
- judged at turn limit (board score): 4 (1%)
- Average game length: 4.1 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation -):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 0 | - |
| 7–10 | 0 | - |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.06; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 395 | 29% |
| 7–10 | 80 | 23% |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | - | 31% |
| o_elfnote | - | 30% |
| o_typhoon | - | 28% |
| o_angelechy | - | 22% |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| decks/final-br.ydk | o_toon | second | 60 | 38% | 17.4 | 14.5 |
| decks/final-br.ydk | o_elfnote | second | 59 | 41% | 11.5 | 8.6 |
| decks/final-br.ydk | o_typhoon | second | 58 | 36% | 10.3 | 8.7 |
| decks/final-br.ydk | o_angelechy | second | 60 | 38% | 9.3 | 7.3 |
| decks/control-weak.ydk | o_toon | second | 60 | 23% | 16.9 | 14.8 |
| decks/control-weak.ydk | o_elfnote | second | 58 | 19% | 9.6 | 7.5 |
| decks/control-weak.ydk | o_typhoon | second | 60 | 20% | 8.8 | 7.9 |
| decks/control-weak.ydk | o_angelechy | second | 60 | 5% | 7.8 | 6.6 |
| **all** | **-** | **28%** |

Opponent's own turn-1 board when they go first: average 5.9 (for reference, your average going first: NaN)

## Games with no result (first 3 error tails)
- empty output

## Sample games to check by eye

**o_toon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 5, LP -700 / 7800)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.4 vs 2.8 (theirs was 5.3), attacks 1, LP you 8000 / opp 7800
- T3 opp: board 6.0 vs 0.4 (theirs was 0.4), attacks 3, LP you 1200 / opp 7800
- T4 you: board 0.6 vs 6.0 (theirs was 6.0), attacks 0, LP you 1200 / opp 7800
- T5 opp: board 9.0 vs 0.6 (theirs was 0.6), attacks 1, LP you -700 / opp 7800

**o_elfnote, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -100 / 8000)
- T1 opp: board 6.5 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.9 vs 6.5 (theirs was 6.5), attacks 1, LP you 7400 / opp 8000
- T3 opp: board 7.5 vs 0.4 (theirs was 0.4), attacks 3, LP you -100 / opp 8000

**o_typhoon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -600 / 8000)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.8 vs 5.3 (theirs was 5.3), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 9.8 vs 0.8 (theirs was 0.8), attacks 4, LP you -600 / opp 8000

**o_angelechy, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -1700 / 8000)
- T1 opp: board 7.9 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 7.9 (theirs was 7.9), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 9.9 vs 0.6 (theirs was 0.6), attacks 3, LP you -1700 / opp 8000

## Paired comparison: decks/final-br.ydk minus decks/control-weak.ydk
- 235 paired games · difference 21.3 pts · standard error 3.7 · REAL difference (over 2 SE)
- o_toon: 15.0 pts over 60
- o_elfnote: 19.3 pts over 57
- o_typhoon: 17.2 pts over 58
- o_angelechy: 33.3 pts over 60

## By opponent board variant
| opponent | board | games | your win rate |
|---|---|---|---|
| o_toon | 1 | 40 | 15% |
| o_toon | 2 | 40 | 20% |
| o_toon | 3 | 40 | 57% |
| o_elfnote | 1 | 39 | 21% |
| o_elfnote | 2 | 38 | 53% |
| o_elfnote | 3 | 40 | 18% |
| o_typhoon | 1 | 39 | 10% |
| o_typhoon | 2 | 39 | 44% |
| o_typhoon | 3 | 40 | 30% |
| o_angelechy | 1 | 40 | 28% |
| o_angelechy | 2 | 40 | 20% |
| o_angelechy | 3 | 40 | 18% |
