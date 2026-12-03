# ROLAD lab database

One place for everything the lab has produced (built Dec 2, 2026).

- lines/ — 6185 deep-searched turn-1 lines (library records: deck order, extra deck, game seed, every engine response, board value).
- results/ — 23 lab runs, 6599 full games (per game: lists, opponent, side, hand, per-turn summary, winner, how).
- reports/ — readable report per lab run.
- branches/ — files from 490 older result branches (ceiling searches, ban pivots, labm, games, h2h, ordsearch).

Not stored before Dec 2: full board states turn by turn (only summaries). From Dec 2 games also save states/ for training.

## Runs (games)
- calib2: 958
- calib3: 320
- calib4: 253
- calib5: 318
- calib6: 631
- calib7: 634
- calib8a: 475
- calib8b: 478
- cardprobe: 0
- de-1: 0
- de-2: 0
- de-3: 0
- de-4: 0
- de-5: 0
- de-6: 0
- de-7: 0
- de-8: 0
- eb-1: 0
- fiend1: 948
- fiend2: 959
- g1-2001: 563
- g1-sw: 62
- libfiend: 0
- data1a: 957 (with board snapshots)- data1b: 2374 (with board snapshots)
- h2h1: 1910 (learned judge vs current player, board snapshots)
- h2h2: 1903 (learned judge v1 vs current player, new deals 760-819)
- hint1: library move-prior test (60 lines)
- crt1: creativity check (pure search on bridge hands)
- fiend3: Fiendsmith in/out, learned judge v2 both seats (1,920)
- sp1: self-play round 1 games (v2 vs v1)
- crt2: creativity check with exploration (8 pushed searches per hand)
- opplib0: opponent turn-1 line library, deals 700-759 (Toon 60, Elfnote 49, Typhoon 60, Angelechy 60)
- opp1: going second vs opponents replaying their own searched turn-1 lines (stopped at 298/960; 80% win — searched boards far too weak)
