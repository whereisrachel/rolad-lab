# Step 1 calibration fiend3
2026-12-02T22:54:36.117Z · deck decks/final-br.ydk · 60 deals per opponent and side, each played twice (only the search seed differs) · 0.5/0.5 min per turn, 2 min on each first turn · up to 10 turns · 6 games gave no result, 9 stalled mid-turn (left out)

## 1. Noise (same deal, only search randomness differs)
- Result flips on 28% of 945 replayed deals
- Smallest real edge a paired test can see (2 standard errors): 7% with 240 games per version, 5% with 480, 3% with 960

## 2. How games ended
- LP: 1866 (98%)
- judged at turn limit (board score): 37 (2%)
- undecided at turn limit: 2 (0%)
- Average game length: 4.5 turns

## 3. Does the board score predict wins?
Going first — your turn-1 board score vs your win rate (correlation 0.29):

| your T1 score | games | win rate |
|---|---|---|
| 0–4 | 293 | 54% |
| 4–7 | 207 | 67% |
| 7–10 | 178 | 74% |
| 10–13 | 263 | 84% |
| 13–+ | 15 | 93% |

Going second — the opponent's turn-1 board score vs your win rate (correlation -0.02; should be negative):

| their T1 score | games | your win rate |
|---|---|---|
| 0–4 | 0 | - |
| 4–7 | 791 | 60% |
| 7–10 | 158 | 44% |
| 10–13 | 0 | - |
| 13–+ | 0 | - |

## 4. Win rates (are the opponents playing like real decks?)
| opponent | going first | going second |
|---|---|---|
| o_toon | 83% | 54% |
| o_elfnote | 62% | 62% |
| o_typhoon | 66% | 62% |
| o_angelechy | 67% | 50% |

## By hold threshold (opponent saves answers for your cards worth >= this)
| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |
|---|---|---|---|---|---|---|
| decks/final-br.ydk | o_toon | second | 117 | 55% | 18.7 | 15.3 |
| decks/final-br.ydk | o_toon | first | 119 | 91% | 13.2 | 10.0 |
| decks/final-br.ydk | o_elfnote | second | 118 | 58% | 16.4 | 12.9 |
| decks/final-br.ydk | o_elfnote | first | 120 | 57% | 19.1 | 15.6 |
| decks/final-br.ydk | o_typhoon | second | 119 | 65% | 14.0 | 12.2 |
| decks/final-br.ydk | o_typhoon | first | 118 | 65% | 15.4 | 13.5 |
| decks/final-br.ydk | o_angelechy | second | 119 | 52% | 11.3 | 8.7 |
| decks/final-br.ydk | o_angelechy | first | 120 | 64% | 10.6 | 8.3 |
| decks/br-nofiend.ydk | o_toon | second | 119 | 54% | 19.6 | 16.3 |
| decks/br-nofiend.ydk | o_toon | first | 119 | 75% | 14.4 | 11.5 |
| decks/br-nofiend.ydk | o_elfnote | second | 119 | 67% | 14.9 | 11.5 |
| decks/br-nofiend.ydk | o_elfnote | first | 120 | 67% | 16.5 | 12.8 |
| decks/br-nofiend.ydk | o_typhoon | second | 119 | 60% | 14.9 | 13.1 |
| decks/br-nofiend.ydk | o_typhoon | first | 120 | 67% | 14.9 | 13.1 |
| decks/br-nofiend.ydk | o_angelechy | second | 119 | 49% | 11.1 | 8.4 |
| decks/br-nofiend.ydk | o_angelechy | first | 120 | 69% | 10.3 | 8.0 |
| **all** | **69%** | **57%** |

Opponent's own turn-1 board when they go first: average 5.9 (for reference, your average going first: 6.7)

## Games with no result (first 3 error tails)
- empty output
- empty output
- empty output

## Sample games to check by eye

**o_toon, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → WIN (LP, turn 3, LP 6100 / -1175)
- T1 guide line: 54/99 steps as written, then the search
- T1 you: board 2.4 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 3.5 vs 0.7 (theirs was 2.4), attacks 1, LP you 6100 / opp 8000
- T3 you: board 5.5 vs 3.5 (theirs was 3.5), attacks 4, LP you 6100 / opp -1175

**o_toon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 5, LP -1800 / 8000)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 5.3 (theirs was 5.3), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 6.8 vs 0.6 (theirs was 0.6), attacks 4, LP you 3000 / opp 8000
- T4 you: board 0.8 vs 6.8 (theirs was 6.8), attacks 0, LP you 3000 / opp 8000
- T5 opp: board 7.0 vs 0.8 (theirs was 0.8), attacks 2, LP you -1800 / opp 8000

**o_elfnote, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → LOSS (LP, turn 6, LP -2600 / 7200)
- T1 guide line: 31/99 steps as written, then the search
- T1 you: board 5.2 vs 0.5 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 4.5 vs 2.7 (theirs was 5.2), attacks 2, LP you 400 / opp 8000
- T3 you: board 0.1 vs 3.0 (theirs was 4.5), attacks 1, LP you 400 / opp 7200
- T4 opp: board 5.5 vs 0.0 (theirs was 0.1), attacks 0, LP you 400 / opp 7200
- T5 you: board 0.1 vs 5.5 (theirs was 5.5), attacks 0, LP you 400 / opp 7200
- T6 opp: board 9.5 vs 0.1 (theirs was 0.1), attacks 1, LP you -2600 / opp 7200

**o_elfnote, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 5, LP -1200 / 8000)
- T1 opp: board 6.5 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 6.5 (theirs was 6.5), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 7.5 vs 0.6 (theirs was 0.6), attacks 3, LP you 1300 / opp 8000
- T4 you: board 0.8 vs 7.5 (theirs was 7.5), attacks 0, LP you 1300 / opp 8000
- T5 opp: board 7.5 vs 0.8 (theirs was 0.8), attacks 1, LP you -1200 / opp 8000

**o_typhoon, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → WIN (LP, turn 3, LP 7400 / -200)
- T1 guide line: 54/99 steps as written, then the search
- T1 you: board 6.5 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 0.0 vs 0.9 (theirs was 6.5), attacks 1, LP you 7400 / opp 8000
- T3 you: board 2.3 vs 0.0 (theirs was 0.0), attacks 4, LP you 7400 / opp -200

**o_typhoon, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 3, LP -400 / 8000)
- T1 opp: board 5.3 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 5.3 (theirs was 5.3), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 7.8 vs 0.6 (theirs was 0.6), attacks 2, LP you -400 / opp 8000

**o_angelechy, you first, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos** → WIN (LP, turn 7, LP 300 / -400)
- T1 guide line: 36/99 steps as written, then the search
- T1 you: board 0.6 vs 0.0 (theirs was 0.0), attacks 0, LP you 8000 / opp 8000
- T2 opp: board 5.2 vs 0.6 (theirs was 0.6), attacks 1, LP you 6500 / opp 8000
- T3 you: board 3.5 vs 2.2 (theirs was 5.2), attacks 0, LP you 3000 / opp 8000
- T4 opp: board 4.7 vs 3.5 (theirs was 3.5), attacks 2, LP you 1800 / opp 8000
- T5 you: board 3.5 vs 2.7 (theirs was 4.7), attacks 0, LP you 800 / opp 8000
- T6 opp: board 2.7 vs 3.5 (theirs was 3.5), attacks 1, LP you 300 / opp 8000
- T7 you: board 3.0 vs 2.7 (theirs was 2.7), attacks 5, LP you 300 / opp -400

**o_angelechy, you second, hand Theorealize Medius, Ash Blossom & Joyous Spring, Magician of Dark Chaos - Black Chaos, Fiendsmith's Tract, Skull Archfiend of Chaos, Artmage Impasto -Recapture-** → LOSS (LP, turn 5, LP -2500 / 8000)
- T1 opp: board 7.9 vs 0.6 (theirs was 0.6), attacks 0, LP you 8000 / opp 8000
- T2 you: board 0.6 vs 7.9 (theirs was 7.9), attacks 0, LP you 8000 / opp 8000
- T3 opp: board 7.0 vs 0.6 (theirs was 0.6), attacks 2, LP you 1000 / opp 8000
- T4 you: board 0.8 vs 7.0 (theirs was 7.0), attacks 0, LP you 1000 / opp 8000
- T5 opp: board 9.5 vs 0.8 (theirs was 0.8), attacks 1, LP you -2500 / opp 8000

## Paired comparison: decks/final-br.ydk minus decks/br-nofiend.ydk
- 945 paired games · difference 0.2 pts · standard error 1.9 · not distinguishable from noise
- o_toon: 8.3 pts over 234
- o_elfnote: -9.5 pts over 237
- o_typhoon: 2.5 pts over 236
- o_angelechy: -0.4 pts over 238

## By opponent board variant
| opponent | board | games | your win rate |
|---|---|---|---|
| o_toon | 1 | 157 | 66% |
| o_toon | 2 | 159 | 64% |
| o_toon | 3 | 158 | 76% |
| o_elfnote | 1 | 158 | 62% |
| o_elfnote | 2 | 159 | 74% |
| o_elfnote | 3 | 160 | 51% |
| o_typhoon | 1 | 158 | 49% |
| o_typhoon | 2 | 159 | 68% |
| o_typhoon | 3 | 159 | 75% |
| o_angelechy | 1 | 159 | 59% |
| o_angelechy | 2 | 160 | 67% |
| o_angelechy | 3 | 159 | 50% |
