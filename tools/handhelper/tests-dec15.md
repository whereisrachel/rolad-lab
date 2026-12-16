# Test results to use in the guide (as of Dec 15, 2026, 18:50 local)

Model: best = 1037.1M (promoted 03:33 local Dec 15, 56.1% vs 984.6M). Self-tests since then (newest up to ~1150M): 46–54%, no promotion.
"Strong" = the opponent searches every decision of the first two turns (much harder than normal play). Numbers are ROLAD win % going 1st / going 2nd.

## Strong-opponent test vs frozen opponent best-317.4M (daily, avg of 5 decks)
| Date | ROLAD model | Strong 1st / 2nd | Normal 1st / 2nd |
|---|---|---|---|
| Dec 11 | 297.4M | 33 / 19 | 70 / 41 |
| Dec 11 | 364.5M | 39 / 19 | 78 / 39 |
| Dec 11 | 478.0M | 42 / 21 | 85 / 43 |
| Dec 12 | 637.6M | 50 / 25 | 83 / 51 |
| Dec 13 | 823.0M | 44 / 30 | 80 / 48 |
| Dec 14 | 996.2M | 48 / 28 | 78 / 49 |
| Dec 15 | 1035–1038M | 54 / 30 | 81 / 54 |

Dec 15 per deck, strong 1st / 2nd: Elfnote Ars Magna 48 / 8, Angelechy 55 / 22, LaD Ritual (Chaos Angelechy) 52 / 70, Toon 68 / 22, Radiant Typhoon 48 / 28.
Mediclius the Extraordinary Power Patron (passcode 4063756) on 45% of ROLAD's going-1st boards; ROLAD won 75% of games with it vs 37% without.

## Strong-opponent test vs the newer frozen opponent best-1037.1M (from Dec 15)
1133.5M (Dec 15 15:50–17:52 local): strong 38 / 22, normal 78 / 41.
Per deck strong 1st / 2nd (normal in brackets): Elfnote 25 / 5 (78 / 18), Angelechy 38 / 18 (70 / 55), Toon 45 / 22 (72 / 32), Typhoon 32 / 15 (90 / 30), LaD Ritual 48 / 52 (80 / 70).

## Full games vs the opponent pool (normal play), 1123.4M
Going 1st 74%, going 2nd 39%. Per deck 1st / 2nd: Angelechy 72 / 42, Elfnote 61 / 18, LaD Ritual 78 / 70, Toon 82 / 38, Typhoon 78 / 28.
Ladder vs three past best models: 80 / 75 / 68.

## 150-hand combo test (fixed hands, no interruptions), best 1037.1M
Average 5.95 monsters on the end board; 6+ monsters on 142/150 hands; Mediclius on 130/150; 107 different end boards; 0 hands that fizzled (3 or fewer monsters where another model made 5+).

## Opponent pool (what the AI trains and tests against)
Elfnote Ars Magna 3/9, Angelechy 2/9, Toon 1/9, Radiant Typhoon 1/9, LaD Ritual 1/9 (YCS Santiago runner-up Chaos/Angelechy list), ROLAD mirror 1/9 — lists from YCS Orlando / Santiago, Nov 2026.

"Mediclius" = Mediclius the Extraordinary Power Patron (4063756). In the guide use full official TCG names from cards.cdb.
