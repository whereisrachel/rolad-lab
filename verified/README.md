# ROLAD controlled playtesting

These commands run finite experiments. They never read a hub token, automatically promote a model, push weights, start a successor or resume legacy shards. The former teacher and strength evaluator used the actual hidden deal in search. Their results are historical only.

## Run from the ygoai branch

Use Python 3.12, PyTorch 2.9.1 CPU, NumPy and the matching project's YGOPro-v1 runtime. Set ROLAD_RUN to the absolute runtime run directory containing decks, script and code_list_ours.txt. Put the native build on PYTHONPATH and its library directory on the native library path. ROLAD_PORT defaults to this branch's port directory. Use separate processes for separate runtimes. The engine uses process-global setup and forced-hand hooks.

Use the 53/15 list with three Ash. Keep all model paths and output directories outside the repository. Use a new output directory each time. Replace the illustrative paths below with the frozen model paths.

```sh
python verified/test_contracts.py
python verified/rulings.py
python verified/checks.py frozen.pt /tmp/checks --depth 0
python verified/league.py /tmp/screen incumbent.pt candidate.pt opponent1.pt opponent2.pt --split screen --n 8
python verified/league.py /tmp/stress incumbent.pt candidate.pt opponent1.pt opponent2.pt --split screen --stress --n 1
python verified/trial.py /tmp/trial frozen.pt training-foe.pt holdout-foe.pt /tmp/checks --games 6 --worlds 3 --depth 0
python verified/playtest.py /tmp/identity frozen.pt opponent1.pt --mode identity
python verified/playtest.py /tmp/search frozen.pt opponent1.pt --mode search --limit 2 --worlds 3 --depth 24 --stress
python verified/review.py export /tmp/screen /tmp/review
python verified/review.py grade /tmp/review /tmp/complete-review.jsonl
```

### How to interpret the outputs

* Checks replay the historical reversal fixture under hidden shuffles and compare the complete candidate score matrix. They reject an impossible observation and run two A/A games. Use --strict for the matching Windows fixture hash. A positive depth uses the model value at the cutoff. Zero requires complete simulated games.
* League holds opponent policy, seat and deal constant across pilots. Each unit of --n adds ten pairs, one per seat against each of five decks. The panel rotates deterministically. Record the predeclared sample size. Never combine natural and forced-interruption results. Inspect per-seat intervals and pair counts. The two-thirds-first summary is a separate weighted estimate. Opponents drawn from earlier versions of this network are internal baselines.
* Search assumes open deck lists. Proposals use the acting player's initial hand, own visible observations, own choices and public match settings. The second seat can condition on a single additional card in hand on turn two. It tries plausible starters based on face-up cards, costs, back-row counts and possible interaction, with some unrestricted proposals. This is a biased proposal distribution. A revealed card might have been searched, milled or drawn after a shuffle. Acceptance still requires reproducing every own observation and choice, and distinct opposing opening hand multisets. The real engine RNG and hidden cards stay outside the proposal function. Simulated opponents choose from their own view. Compare all candidates on the same accepted worlds. Insufficient support returns the plain policy and produces no training target. Observations may omit rules context known to a human.
* Trial runs a bounded head-only policy update from a shared stochastic batch of completed games with a frozen opponent and clipped objective. It compares this with the same update plus soft targets from matched search at the first meaningful decision per game. The encoder, memory and critic stay frozen. This avoids stale teacher memory. Uniform teacher scores are skipped. A versioned single-use SQLite ledger reserves before consumption. Reopening cannot restore sample credit. The result is an ablation, not a replacement for an adequately powered multi-seed training program. Compare wall time, additional search seconds and held-out wins. Output weights remain experimental.
* Playtest uses two first-seat deals per second-seat deal. A/A must reproduce exactly. Reshuffle preserves five opening cards and engine seed. Swap mode requires a separately registered variant deck in an isolated runtime, one equal-size substitution, an identical Extra Deck and known card IDs. Supply --list NAME and optionally --variant-weights PATH. Shared weights measure transfer. Separate weights require equal training budgets. These are diagnostics until the pilots are independently qualified.
* Review exports only the first divergence per pair. Hand reviewers the generated review.html alone. Keep private-key.jsonl separate. Some divergences concern placement. Multiple moves can be acceptable. A complete score requires a reason and skill category for each item. Use separate expert-authored situations and independent matches for generalization.
* The gate command takes a screen directory and an independent confirmation directory. It requires the same pilots and assets, different opponent panels, all matchups, at least 100 pairs per matchup and seat per phase, and positive conservative lower bounds. It can only recommend expert review. Never reuse the confirmation cases for tuning. It does not certify human strength or promote anything.

### Second-seat experiments

These finite experiments are separate from promotion. Keep ROLAD_CK, ROLAD_RUN and ROLAD_PORT absolute. Set ROLAD_CK to a frozen copy of the checkpoint collection with its original filenames. The example lineup expects the 2,226.7M incumbent as best.pt, the 2,634.3M challenger and the intervening snapshots listed in lineup.py. Inspect the frozen plan before playing. Model order within each average matters for reproducibility. Never reuse a split for a new claim.

```sh
python verified/lineup.py /tmp/challenge --split unique-a
for i in 0 1 2 3 4; do python verified/paired.py /tmp/challenge --shard "$i" || exit 1; done
python verified/paired.py /tmp/challenge
python verified/pressure.py /tmp/pressure --prepare /tmp/challenge --split unique-b
for i in 0 1 2 3; do python verified/pressure.py /tmp/pressure --shard "$i" || exit 1; done
python verified/pressure.py /tmp/pressure
python verified/board_checks.py /tmp/trial training-foe.pt frozen.pt /tmp/roots --attempts 12
python verified/intervention.py /tmp/challenge /tmp/fixed-six
python verified/intervention.py /tmp/challenge /tmp/fixed-board --same-board
python verified/sequence.py /tmp/timing --prepare /tmp/challenge --split unique-c
for i in 0 1 2 3; do python verified/sequence.py /tmp/timing --shard "$i" || exit 1; done
python verified/sequence.py /tmp/timing
for i in 0 1 2 3; do python verified/transfer.py /tmp/timing /tmp/partners --shard "$i" || exit 1; done
python verified/transfer.py /tmp/timing /tmp/partners
```

* Paired runs twenty natural deals per matchup. Four games per deal isolate the old opponent pool, matchup-specific opponents, matchup-specific ROLAD pilots and the effect of adding one search at the first turn-two idle menu with multiple options. The locked example requires two distinct matching hands within six attempts. It compares the top two moves for 32 steps, keeping the original move unless the mean improves by more than 0.12 with no sampled reversal. A truncated rollout uses the critic. A changed move alone earns no win credit.
* Pressure runs twelve new deals per matchup. Before the game the first player privately rehearses three policies with its own five cards and the same independently sampled unseen cards. It selects the lowest simulated ROLAD value at the first main action, with a terminal result taking precedence if the game already ended. The second player uses either the incumbent or three separate recurrent policies. A majority decides. With three different top choices, the highest mean probability wins. All votes use the same restricted menu. The policies share training ancestry.
* The final command for each panel verifies every real game by replaying the moves through the native engine. Reports include discordant pairs and an exact two-sided sign test over those pairs. Deck-level outcomes are descriptive. No arm can authorize scaling. Small tests and close relatives of the incumbent cannot establish mastery.
* Board checks require a saved trial with rollouts and matching runtime and model hashes. They compare coverage at the saved roots and re-evaluate one root with a different hidden opponent opening and engine seed. They fail if no hidden twin qualifies or any score changes. Root checks reuse development games. Keep them separate from both fresh panels.
* Intervention repeats a particular six-card opening against Toon. It compares an initial Nervedo activation with an Apprentice Illusion Magician Special Summon, then lets the same recurrent policy continue. If either action is unavailable, both arms keep the baseline. The default samples twenty new opposing deals. The same-board mode keeps the original opposing deal and engine seed and reshuffles only ROLAD's remaining pile eight times. These correlated cases test sensitivity to hidden cards. They do not measure the natural win rate.
* Sequence compares the unmodified incumbent with a single optional opening rule. Against Toon on turn two, at the first idle menu, if the model would activate Nervedo and holds Skull Archfiend of Chaos, try an available Apprentice Illusion Magician Special Summon. All subsequent choices use the same policy. The primary drill holds the original six cards fixed. The secondary drill samples the other three cards and shuffles the six draw positions. Both use forty fresh deals each. Keep this rule experimental and report all pairs, including those where it never triggers.

The partner drill compares the same timing rule on 24 new Toon deals. The last three slots stay fixed, including the Apprentice draw. The first three slots keep their original cards, swap one at a time or swap all three. Replacements are sampled without replacement from deck copies outside the original six card identities. A swap exchanges the chosen opening card with its replacement in the unseen pile. The five comparisons share opposing deals and engine seeds. Treat the results as correlated diagnostics. The fixed split is for reproducibility and cannot provide new independent evidence on reruns.

### Boundaries

One worker and one runtime per process. Use a job timeout in addition to the between-game budget. Incomplete jobs, over-cap menus, 1,000-step endings, engine exceptions, ambiguous zero rewards and missing pairs are ineligible. Native adjudication and unsupported action paths still need independent ruling fixtures. The Pendulum filter targets special summons from a Pendulum card in the spell/trap zone and leaves effect activation available. Validate edge cases in the chosen ruleset. Do not infer tournament legality, arbitrary new-card competence or side-deck ability from these tests.
