# Task for Claude Code: updated ROLAD guide + full hand helper from the self-learning AI

Written Dec 15, 2026 (18:50 local, Calgary, UTC-6) by Claude in Belal's claude.ai "ROLAD Guide" chat, at Belal's request:
"make an updated guide with the full hand helper based on the testing thus far … i want to try it out".

## 1. What to deliver

One web page with two parts:
1. **Hand helper**: pick any 5 cards from the deck (or deal a random hand) → the exact turn-1 line the AI's best model plays
   with that hand going first, step by step, plus the end board and the cards left in hand. It must cover **every one of the
   401,478 distinct opening hands exactly** (Belal, Nov 29: "the hand helper must have a searched line for every possible
   hand" — he was angry when it showed a borrowed line for an unsearched hand). Until the full run lands, a partial version may
   fall back to "closest played hand", clearly labelled.
2. **Guide**: what the AI does with the deck, from its own games only (stats in step 6) and the test results in
   `tests-dec15.md`.

Belal on the old guide (Dec 8): "the guide came from garbage testing" — build this one only from the AI's games and tests.
Keep it one clean guide: no meta commentary, no version notes, no lab/test-method remarks beyond one short footer line
(Belal, Nov 29). Official TCG card names everywhere (they come from `cards.cdb`).

## 2. Ground rules (do not break)

- **Do not touch the AI training or the planners.** The PC trains on its GPU around the clock; the cloud planners use 33 of
  the 40 GitHub job slots (workflow ygo-planner.yml on main + code in branch ygoai/port). Don't edit, cancel or re-run
  ygo-planner, ygo-bugcheck, ygo-demos, ygo-strong, ygo-learner, and don't change anything under `port/` or `node/`.
  Don't run the heavy job on Belal's PC (his rule: lab work on GitHub, not his PC).
- **GitHub capacity**: at most **5** jobs of the new workflow at once (leaves room for bug checks and evals).
  The keeper starts 3 daily strong tests (15 jobs) at ~03:17 local: avoid having jobs running 03:00–06:30 local, or accept
  that those tests queue behind you (prefer not to).
- **Secrets**: never print, log or commit tokens, `worker.json`, `hub.json`, or the hub URL. Nothing here needs them.
- **Times**: tell Belal times in Calgary local time only (UTC-6). Never show UTC.
- **Card names**: "MoDC" = Magician of Dark Chaos - Black Chaos. "Black Chaos" is a different card (98684220). Never shorten
  MoDC to "Black Chaos". "Mediclius" = Mediclius the Extraordinary Power Patron (4063756).
- **Commits** end with a `Co-Authored-By:` line naming the Claude model, like the other commits in the repo.
- **Check early and often**: Belal hates hours lost to a broken run. Smoke-test first, then check the full run within
  15 minutes of starting and every ~30 minutes after (job states, lines written, failures).
- Talk to Belal plainly: point form, numbers first, no hedging; only message him when something is ready or broken.

## 3. Inputs

| What | Where |
|---|---|
| Repo | `whereisrachel/rolad-lab` (public) |
| Model code | branch `ygoai`, `port/model.py` (RNNAgent) |
| Engine + decks + card DB | branch `ygoai-runtime`, `ygoai-runtime.tar.gz` → `rt/` (`rt/run/decks/final-br.ydk`, `rt/run/code_list_ours.txt`, `rt/ygo-agent/assets/locale/en/cards.cdb`, `rt/lib`) |
| Best model | branch `ygoai-panel`, `fixed/best-1037.1M.pt` (current best since 03:33 local Dec 15). If Belal's PC log `C:\ROLAD-Lab\ROLAD-Lab\ygoai\checkpoints-gpu\self-tests.log` shows a newer "-> NEW BEST" before you start, ask Belal whether to use it (it is `checkpoints-gpu\best.pt` on his PC) |
| Deck | `final-br` = Belal's v8.1 list, 52 Main / 15 Extra. Don't change it |
| Scripts | this folder `tools/handhelper/` in branch `ygoai` |
| Test numbers for the guide | `tools/handhelper/tests-dec15.md` |
| Old helper page (design + matching code to reuse) | `tools/handhelper/old-helper-index.html` (Dec 13, 691.9M model, ~1k hands) |
| Live guide | claude.ai artifact `af20736c-6255-4f11-a181-41ac946c0fe0` ("the guide" — Belal wants ONE guide, updated in place) |

Python setup (Linux, same as the planner jobs):
```
mkdir rt && tar -xzf ygoai-runtime.tar.gz -C rt
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install numpy optree dm-env gym gymnasium msgpack packaging
export PYTHONPATH=$PWD/rt/ygo-agent:$PWD/rt/ygo-agent/ygoenv LD_LIBRARY_PATH=$PWD/rt/lib PORT=<repo>/port RUN=$PWD/rt/run RT=$PWD/rt
```
The engine build is Linux x86-64 (Python 3.12). On Windows use WSL, or do the running (steps 1–4) in GitHub Actions only; steps 5–8
(pack, stats, page, publish) only need Python + `cards.cdb`.

## 4. Scripts in this folder

- `make_hands.py DECK.ydk OUT.jsonl` — all 401,478 distinct hands, `{"i": index, "h": [5 passcodes], "s": duel seed}`, in a
  fixed random order (seed 20261215), so any prefix is a random sample. Deterministic.
- `runb.py MODEL HANDS OUT [B=12] [shard_index shard_count]` — plays turn 1 for each hand: ROLAD goes first with that exact
  opening hand (forced deck order), the opponent (o_typhoon) always passes (never interrupts), ROLAD plays the model's top
  move every time. Writes one JSON line per hand with the engine's log lines, the end board snapshot and `ok`. Resumable (skips
  hands already in OUT); env `TODO=file` limits it to listed hand indices. Tested Dec 15 on 1037.1M: 96/96 ok, about 1–2 hands
  per second per process.
- `parse.py OUT.jsonl <i>` — prints one hand's line as readable steps (use it to eyeball results). `parse(rec)` returns
  `(steps, used_hand_card_names, deck_picks)`.
- `pack.py` — the Dec 13 packer (one `data.json`; fine for a few thousand hands, NOT for 401k — see step 5).
- `ygo-handlines.yml` — the GitHub workflow for the big run. Already on `main` as `.github/workflows/ygo-handlines.yml`
  (manual-only; it does not affect other workflows). Not yet run on GitHub — the smoke test (step 2) is its first run.

## 5. Steps

### Step 1 — local check (10 min)
Run `make_hands.py`, then `runb.py` on the first ~50 hands, then `parse.py` on 3 of them. Every record should have `ok: true`
and a non-empty board. Look at the steps: they should read like a real turn.

### Step 2 — GitHub smoke test (15 min)
Dispatch:
`gh workflow run ygo-handlines.yml -R whereisrachel/rolad-lab --ref main -f jobs='[0]' -f total=1 -f limit=100 -f minutes=20 -f wave=smoke`
Check: job succeeds, `nproc` prints 4, artifact `handlines-smoke-0` has 4 files with ~100 lines each, all `ok`. Note the
speed (hands per hour per job) from the file sizes and the job time — use it to size step 3.

### Step 3 — full run in waves
Each job runs 4 processes for `minutes` (max ~320, the job limit is 350). Pick `total` so one wave covers what fits;
e.g. at ~14k hands/hour/job, 5 jobs × 5.3 h ≈ 370k → 2 waves. Example wave 1:
`gh workflow run ygo-handlines.yml -R whereisrachel/rolad-lab --ref main -f jobs='[0,1,2,3,4]' -f total=5 -f minutes=320 -f wave=w1`
(each process takes every 20th hand; a cut-off process leaves the rest of its share undone — that's fine, step 4 finds it).
Download artifacts with `gh run download <run id> -R whereisrachel/rolad-lab -D lines/`.
Start the first wave as soon as the smoke test passes; Belal wants to try it out, so also build and publish a **partial**
version (steps 5–8) once the first ~50k hands are in, and update it when the rest lands.

### Step 4 — merge + coverage
Merge all `lines_*.jsonl.gz`, keep one record per hand index (prefer `ok`). List missing or not-`ok` indices, commit that list
to branch `ygoai` (e.g. `tools/handhelper/todo/w2.txt`) and dispatch the next wave with `-f todo=tools/handhelper/todo/w2.txt`.
Repeat until 401,478/401,478 are `ok` (a hand that fails twice: record it and show "no line" for it — report the count).

### Step 5 — the data format (must fit claude.ai artifact limits)
`pack.py` makes ~1 KB per hand → ~400 MB for all hands: far too big. Artifact limits: ≤32 MB per file, ≤64 MB per publish
call, ≤256 files per call (files from earlier calls stay). Aim for **≤ 60 MB total, every file ≤ 8 MB**, loaded on demand:
- Many hands play the same line (unused cards just stay in hand). Make a **line** = (steps, end monsters, end Spell/Trap +
  Pendulum cards, cards added to hand during the turn that are still there) and keep each unique line once. Give each line an id.
- **Hand → line id**: the page can rebuild the 401,478-hand order itself (same enumeration as `make_hands.py`: sort the deck's
  distinct passcodes, recurse taking the most copies first) and map each hand to its index; store one Uint32 (or 3 bytes) per
  hand in index order in a binary file (~1.2–1.6 MB). Verify the JS enumeration matches Python on a few thousand hands.
- **Lines** in shards (e.g. `lines/000.json` … by line id) holding the string-table ids; a shared string table + card table.
  The page fetches only the shard it needs.
- Left in hand = (cards the line added to hand and kept) + (your 5 cards minus the ones the line used). Use the per-hand
  `used` set from `parse.py` (check it against the board/hand snapshot).
- If even that is too big, drop identical sub-step text, shorten strings, or gzip-friendly JSON; don't drop hands.

### Step 6 — guide stats (weight every hand by how often it is drawn)
Distinct hands are not equally likely. Weight hand h by `prod over its cards of C(copies in deck, copies in hand) / C(52, 5)`.
Compute and show:
- How often the AI's turn 1 ends with: Mediclius the Extraordinary Power Patron; 6+ monsters; average monsters; average total
  board (monsters + Spell/Trap).
- Most common end boards (top 10 by draw weight), each with how often it happens and one example hand (link into the helper).
- **Openers**: for each main deck card, when it is in the opening hand — how often the line uses it, and the average board
  (and Mediclius rate) vs hands without it. This shows which cards are starters, extenders and which sit unused.
- Weakest hands: the draw-weighted share of hands ending with ≤3 monsters, with the commonest such hands.
- From `tests-dec15.md`: going-1st / going-2nd win rates vs each opponent deck (strong and normal), Mediclius 75% vs 37%,
  and that the AI wins far more going 1st. Keep it short and visual (small tables or bars).
Present everything plainly ("When you open X, the AI uses it N% of the time…"). No lab/method talk beyond the footer.

### Step 7 — the page
Start from `old-helper-index.html` (its look, card colour chips by card type, deal buttons, step list, end board, left in hand,
the `[[Card Name]]` chip markup). Changes:
- Two tabs or sections: **Hand helper** and **Guide**. Mobile-first (Belal mostly uses his phone): 380 px wide must work, tap
  targets ≥ 44 px, light/dark.
- Helper: exact line for the exact hand (always available once the full run is in). Header line: which model ("best model,
  1037.1M") and "going first, no interruptions".
- "Deal a random hand" must deal by real draw odds (shuffle the 52-card deck).
- Show progress while a shard loads; never freeze the page (401k-hand enumeration in JS takes well under a second; do it once).
- Footer (one line): lines are the AI's own turn-1 play on the game engine with no opponent interruptions; Nervedo's random
  banish of the top 3 cards can make that step differ in a real game; no Pendulum Summons are used.
- No external scripts except fonts; everything else in the artifact's own files.

### Step 8 — publish
- If you have the claude.ai artifact tools (`claude-artifacts` MCP: `publish_files`, `list_files`, `get_artifact`): publish to
  the **existing guide artifact `af20736c-6255-4f11-a181-41ac946c0fe0`** (Belal wants one guide updated in place, not copies).
  Read its live version first (`get_artifact` / `list_files`) and pass it as `base_version`; use `mode: "replace"` so the old
  lab files go (old versions stay in the artifact's history). Upload the data in several calls if needed (≤64 MB, ≤256 files
  per call; later calls use `mode: "patch"`).
- If you don't have those tools: commit the finished site (index.html + data files) to a new branch `guide-site` in the repo
  (folder `site/`), and tell Belal it's ready to publish; the claude.ai chat can publish it from there. (GitHub Pages is also
  on for this repo, building from `main` — `gh api repos/whereisrachel/rolad-lab/pages` shows the folder — if Belal would
  rather open it there; ask him first, Pages makes it public.)
- Open the published page and check on a narrow (phone) width: 20 random hands show a line, end board and hand; a few known
  hands from `parse.py` match exactly; the guide numbers add up; nothing logs errors in the console.

### Step 9 — report to Belal
Short, point form, numbers first, local times: link, how many hands covered (should be all 401,478), headline stats (Mediclius
rate, 6+ monster rate, top 3 boards, best and worst openers), anything that failed. Mention the guide is going-first only
(going-second lines aren't in the helper yet; the win rates are in the guide).

## 6. Sanity facts to check against
- 52-card deck, 35 distinct cards, 401,478 distinct hands.
- 150-hand combo test (1037.1M): average 5.95 monsters, 6+ on 142/150, Mediclius on 130/150. Draw-weighted stats over all
  hands should be in the same area (not identical: different hands).
- Hand `i` uses duel seed `1000 + i`; the same model + hand + seed should give the same line (re-run 5 hands to confirm;
  rare differences can come from batched float maths — keep the first result).
