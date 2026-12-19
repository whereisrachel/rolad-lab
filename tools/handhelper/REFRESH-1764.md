# Guide refresh with the 1764.5M model: fast, on Belal's PC + spare cloud slots (Dec 19)

Belal (Dec 19 08:42): "create something for Claude Code to do it lightning fast with my PC that doesn't interrupt the testing".

**Job:** re-run the hand helper (the AI's turn-1 line for all 401,478 distinct opening hands) and the guide stats with the
current best model **best-1764.5M**, then update the existing guide artifact in place. Same pipeline as Dec 15
(`tools/handhelper/README-CLAUDE-CODE.md`, steps 4–9). This file only changes **where it runs and how fast**.

## Hard rules: the testing must not slow down
- **Training on the PC's graphics card is untouchable.** Never use the GPU for this. Never stop, restart or edit anything
  under `C:\ROLAD-Lab\ROLAD-Lab\ygoai\gpu\` or `...\ygoai\checkpoints-gpu\` (read-only: logs and best.pt). Don't touch
  `search-worker.off`. Stop only the processes you started, by their process id.
- **Speed guard:** training speed must stay at **≥ 97% of the baseline** the whole time (step 1). The guard script
  (step 5) enforces it.
- **Cloud: at most 4 `ygo-handlines` jobs at once.** 33 of the 40 GitHub slots run the planners; the rest are for evals
  (2 jobs every 4 h) and bug checks (1 job every 3 h), which must not wait.
- **No `ygo-handlines` job may be running 03:00–07:00 local (UTC-6)**: the daily strong tests need those slots (30 jobs from
  03:17). So don't dispatch a wave with `minutes` that would run past 03:00 local.
- Secrets: never print or commit tokens, `worker.json`, `hub.json` or the hub URL. Times to Belal: his local clock (UTC-6) only.
- Commits end with a `Co-Authored-By:` line naming your Claude model.

## Step 0: set up (5 min)
- Work in a new folder `C:\ROLAD-Lab\guide-refresh\`. Get `tools/handhelper/` from branch `ygoai` of
  `whereisrachel/rolad-lab` (git or `gh api`). Read `README-CLAUDE-CODE.md` there: it has the tools, data format, page and
  publish steps.
- Model: `fixed/best-1764.5M.pt` on branch `ygoai-panel` (17,411,711 bytes, sha256 starts `fae03ce16f1d9951`). Use this
  same file on the PC and in the cloud. If a newer best shows up in `self-tests.log` during the run, don't switch: finish
  with 1764.5M.

## Step 1: training baseline (5 min)
- From `checkpoints-gpu\train-gpu.log`: moves/s = Δ`global_step` / Δtime between consecutive `global_step` lines,
  averaged over the last 10 lines. **Don't use the `SPS=` field**: it's an average since the last START.
  Expect ~2,100/s (81,920 moves every ~39 s; `learn=` ~7.3–8.2 s). Note the START count (38 at 08:35 Dec 19).
  If it changes while you run, stop your workers and find out whether you caused it.

## Step 2: run it on Windows (15 min)
- The PC already runs the game engine natively (`search_worker.py` used it). Look at how `ygoai\gpu\train-gpu.ps1`
  starts `search_worker.py` (Python interpreter, PYTHONPATH, DLL folder, working dir, `.pyd` engine) and run `runb.py` the
  same way. `runb.py` was written for the Linux cloud runtime; adapt paths with env vars/args only, keep its logic.
- Every worker: **Idle priority**, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `torch.set_num_threads(1)`, device CPU.
- Check: 50 hands → `parse.py` reads them, all `ok`. Hand `i` uses duel seed `1000 + i`; re-run 5 hands and confirm the
  same lines.

## Step 3: tune speed (10 min, 1 worker)
- Try batch `B` = 12, 24, 48 (lockstep games per process); keep the fastest hands/hour. Rare line differences from batched
  float maths are fine (keep the first result).

## Step 4: cloud smoke test (15 min, in parallel with step 3)
`gh workflow run ygo-handlines.yml -R whereisrachel/rolad-lab --ref main -f jobs='[0]' -f total=1 -f limit=100 -f minutes=20 -f model=fixed/best-1764.5M.pt -f wave=smoke1764`
Check: success, ~100 `ok` lines per file. Dec 15 speed was ~14k hands/hour per job (4 processes).

## Step 5: PC ramp with a guard
- Start workers one at a time. After each, wait 3–4 min and re-measure training moves/s (step 1 method).
  Keep adding while it's **≥ 97% of baseline**; when it dips below, remove the newest worker and stop adding.
  Expect 3–6 workers (12 threads; the training actor needs its share).
- Leave a small guard script running for the whole job: every 2 min it measures training moves/s and kills the
  newest worker if it's below 97% for 2 checks in a row. Log to `guide-refresh\pc-speed.log` (local times).

## Step 6: most-drawn hands first
- Sort all 401,478 hand indices by draw weight (README step 6 formula). Coverage of real draws:
  top 25k = 27.8%, top 50k = 42.2%, **top 100k = 61.2%**, top 200k = 82.6%, top 300k = 94.0%.
- Chunks: **A** = top 100k, **B** = next 100k, **C** = the remaining 201,478. Split each chunk between the PC and the cloud
  in proportion to their measured speeds (PC workers × hands/hour vs 4 jobs × hands/hour). Commit the cloud part as todo files
  on branch `ygoai` (`tools/handhelper/todo/r1764-A.txt` …) and dispatch with
  `-f jobs='[0,1,2,3]' -f total=4 -f todo=<file> -f model=fixed/best-1764.5M.pt -f minutes=<fits before 03:00 local>`.
- Whichever side finishes early takes over the other's unfinished part (re-split via a new todo file / new PC queue).

## Step 7: publish in stages
- The live guide (artifact `af20736c-6255-4f11-a181-41ac946c0fe0`) already holds a line for every hand from 1037.1M.
  **After chunk A**, publish: the 1764.5M line where it exists, otherwise the 1037.1M line marked
  "older model's line, update coming". Then update after B and after C. The final version has 1764.5M lines only.
- Every hand always shows an exact line for that exact hand. Never show a borrowed line from a different hand.
- Pack, stats, page and publish: README steps 5–8 (`packall.py`, `build.py`, `site-index.html`; publish with
  `base_version`, `mode: "replace"` then `"patch"`). Header label: "best model, 1764.5M".
- Test numbers for the guide section (replace the Dec 15 ones):
  - 150-hand combo test, 1764.5M: average 5.90 monsters, 6+ on 135/150, Mediclius on 139/150, 115 different boards,
    0 combo slips.
  - Daily strong test (Dec 19, vs the frozen 317.4M opponent): going 1st 46% vs strong play (83% normal),
    going 2nd 24% (49% normal).
  - Elfnote 55/8, Angelechy 30/28, LaD Ritual 52/58, Toon 60/15, Typhoon 35/12 (going 1st / 2nd, strong).
  - It beat 1523.7M 55.5% head to head; 1523.7M beat 1037.1M 55.5%.

## Step 8: finish
- Stop every worker you started, by process id, and remove nothing else. Confirm training moves/s is back at baseline.
- Report to Belal: point form, numbers first, local times. Include the link, hands covered (must be 401,478),
  Mediclius rate, 6+ rate, top 3 boards, best and worst openers, PC workers used, the lowest training speed seen,
  and total time taken.

## Sanity facts
- 52-card deck, 35 distinct cards, 401,478 distinct hands. Draw-weighted stats should sit near the 150-hand test above.
- Card names: official TCG names. "Magician of Dark Chaos - Black Chaos" (MoDC) is not "Black Chaos" (a different card).
  Mediclius = Mediclius the Extraordinary Power Patron.
