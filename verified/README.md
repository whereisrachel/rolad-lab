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
* Search assumes open deck lists. Only own initial hand, observed state hashes, own choices and public match settings enter proposals. The real engine RNG and hidden cards stay outside the proposal function. Simulated opponents choose from their own view. Accept only simulated histories reproducing every own observation. Compare all candidates on the same accepted worlds. Insufficient evidence returns the plain policy and produces no training target. Rare late states often have low acceptance. Model-based rollouts are an approximation. Observations may omit rules context known to a human.
* Trial runs a bounded head-only policy update from a shared stochastic batch of completed games with a frozen opponent and clipped objective. It compares this with the same update plus soft targets from matched search at the first meaningful decision per game. The encoder, memory and critic stay frozen. This avoids stale teacher memory. Uniform teacher scores are skipped. A versioned single-use SQLite ledger reserves before consumption. Reopening cannot restore sample credit. The result is an ablation, not a replacement for an adequately powered multi-seed training program. Compare wall time, additional search seconds and held-out wins. Output weights remain experimental.
* Playtest uses two first-seat deals per second-seat deal. A/A must reproduce exactly. Reshuffle preserves five opening cards and engine seed. Swap mode requires a separately registered variant deck in an isolated runtime, one equal-size substitution, an identical Extra Deck and known card IDs. Supply --list NAME and optionally --variant-weights PATH. Shared weights measure transfer. Separate weights require equal training budgets. These are diagnostics until the pilots are independently qualified.
* Review exports only the first divergence per pair. Hand reviewers the generated review.html alone. Keep private-key.jsonl separate. Some divergences concern placement. Multiple moves can be acceptable. A complete score requires a reason and skill category for each item. Use separate expert-authored situations and independent matches for generalization.
* The gate command takes a screen directory and an independent confirmation directory. It requires the same pilots and assets, different opponent panels, all matchups, at least 100 pairs per matchup and seat per phase, and positive conservative lower bounds. It can only recommend expert review. Never reuse the confirmation cases for tuning. It does not certify human strength or promote anything.

### Boundaries

One worker and one runtime per process. Use a job timeout in addition to the between-game budget. Incomplete jobs, over-cap menus, 1,000-step endings, engine exceptions, ambiguous zero rewards and missing pairs are ineligible. Native adjudication and unsupported action paths still need independent ruling fixtures. The Pendulum filter targets special summons from a Pendulum card in the spell/trap zone and leaves effect activation available. Validate edge cases in the chosen ruleset. Do not infer tournament legality, arbitrary new-card competence or side-deck ability from these tests.
