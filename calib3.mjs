// calib3 (Dec 1): going second into preset real end boards (Toon, Elfnote) with per-deck defense rules; arms = opponent hold threshold.
// Step 1 — can the lab be trusted? (Belal, Nov 30: "be honest if you can make it productive")
// Full games (fullgame.mjs) with the guide deck vs real meta decks, going first and second. Every deal is played TWICE (A and A'), same hands,
// same opponent shuffle, only the search's random seed differs. Answers four questions:
//  1. Noise: how often does the same deal flip result just from search randomness? -> smallest edge a paired test can detect
//  2. Endings: how many games end by LP / deck-out vs being judged at the turn limit by the board score (circular)
//  3. Score: does a bigger turn-1 board score actually win more full games? (going first: our board; going second: theirs)
//  4. Bot sanity: are win rates plausible for real matchups (a 95% win rate vs a meta deck means the opponent bot is weak)
// node calib2.mjs '<json>' { id, deck, opps, n, min, omin, t1, turns }
import fs from 'fs'; import os from 'os'; import { spawn, execSync } from 'child_process'; import { runRemote, poolDyn } from './src/remote.mjs';
const t = JSON.parse(process.argv[2]); const ID = t.id || 'calib2'; const DECK = t.deck || 'decks/final-br.ydk';
const OPPS = (t.opps || ['o_angelechy', 'o_artmage', 'o_elfnote', 'o_elfnote_am', 'o_toon', 'o_typhoon']).filter(o => fs.existsSync(`decks/${o}.ydk`));
const N = t.n ?? 40, MIN = t.min ?? 0.5, OMIN = t.omin ?? 0.5, T1 = t.t1 ?? 1.5, TURNS = t.turns ?? 10;
const LIM = Math.max(MIN, OMIN) * 1.5 * TURNS + 1.5 * T1 + 6;
const ARMS = t.deckArms || t.t1Arms || t.evalArms || (t.modelArms && Object.keys(t.modelArms)) || t.arms || [2.6, 3.0]; const LD = t.libDeals ? JSON.parse(fs.readFileSync(t.libDeals, 'utf8')) : null; const AX = t.deckArms || t.t1Arms || t.evalArms || t.modelArms; const SIDES = t.sides || ['second']; const jobs = []; for (let s = 0; s < N; s++) for (const o of OPPS) for (const side of SIDES) for (const arm of ARMS) for (const rep of [1, 2])
  jobs.push({ opp: o, side, rep, arm, seed: (t.s0 ?? 700) + s, oppSeed: 3100 + ((t.s0 ?? 700) - 700 + s) * 17 + OPPS.indexOf(o) * 1000 });
const LDA = t.libDealsArms ? JSON.parse(fs.readFileSync(t.libDealsArms, 'utf8')) : null;
const libx = (j) => { const L = LDA ? LDA[j.arm] : LD; if (!L || !L.length || j.side !== 'first') return {}; const D = L.find(x => x.seed === j.seed) || L[(j.seed - 700) % L.length]; return { order: D.order, extra: D.extra, gseed: D.gseed, ...(t.t1Arms && j.arm === 'search' ? {} : { t1steps: D.steps }) }; };
const OL = t.oppLib ? JSON.parse(fs.readFileSync(t.oppLib, 'utf8')) : null; // Dec 2: opponent line library { 'decks/o_x.ydk': [records] } — opponent going first plays its own searched line for its own hand
const oppx = (j) => { if (!OL || j.side !== 'second') return {}; const L = OL[`decks/${j.opp}.ydk`]; if (!L || !L.length) return {}; const D = L.find(x => x.seed === j.seed) || L[((j.seed % L.length) + L.length) % L.length]; /* Dec 3: rotate through the whole library across rounds */ return { oppOrder: D.order, oppExtra: D.extra, gseed: D.gseed, oppT1steps: D.steps, oppBoard: false, oppSkipT1: false }; };
const args = (j) => ({ ...libx(j), ...(t.evalArms ? { learned: j.arm === 'learned' ? [0] : [], valueModel: t.valueModel || 'data/value-v0.json' } : {}), ...(t.modelArms ? { learned: [0, 1], valueModels: { 0: t.modelArms[j.arm], 1: t.oppModel } } : {}), ...(t.learnedBoth && !t.modelArms ? { learned: [0, 1], valueModel: t.valueModel } : {}), deck: t.deckArms ? j.arm : DECK, opp: `decks/${j.opp}.ydk`, seed: j.seed, oppSeed: j.oppSeed, first: j.side === 'first' ? 'me' : 'opp', minutes: MIN, oppMinutes: OMIN, maxTurns: TURNS, t1Minutes: { 0: T1, 1: t.t1opp ?? T1 }, sseed: j.rep, oppRules: true, oppBoard: j.side === 'second', oppSkipT1: j.side === 'second', oppThr: AX ? (t.thr || 2.6) : j.arm, oppBoardVar: t.boardVars ? (j.seed - 700) % t.boardVars + 1 : 1, fair: t.fair !== false , ...oppx(j) });
const local = (j) => new Promise(ok => { const p = spawn(process.execPath, ['--no-warnings', '--max-old-space-size=2500', 'fullgame.mjs', JSON.stringify(args(j))], { stdio: ['ignore', 'pipe', 'ignore'] });
  let o = ''; p.stdout.on('data', b => o += b); const tm = setTimeout(() => { try { p.kill(); } catch {} }, LIM * 60000); p.on('close', () => { clearTimeout(tm); ok(o); }); });
console.log(`calib3 ${ID}: ${jobs.length} games (${OPPS.length} opponents x 2 sides x ${N} deals x 2 replays)`); let done = 0;
// live snapshot (GitHub runs only, Nov 30): push the partial report to branch lab-<id> at most every 15 min, so a bad run can be stopped early
let lastLive = 0;
function live(force) { if (!process.env.LIVE_TOKEN || !process.env.LIVE_REPO) return; if (!force && Date.now() - lastLive < 15 * 60000) return; lastLive = Date.now();
  try { const dir = `/tmp/live-${ID}`; fs.rmSync(dir, { recursive: true, force: true }); fs.mkdirSync(dir + '/reports', { recursive: true }); fs.mkdirSync(dir + '/results', { recursive: true });
    fs.copyFileSync(`reports/${ID}.md`, `${dir}/reports/${ID}.md`); if (fs.existsSync(`results/${ID}.json`)) fs.copyFileSync(`results/${ID}.json`, `${dir}/results/${ID}.json`);
    const sh = (c) => execSync(c, { cwd: dir, stdio: 'ignore' }); sh('git init -q . && git config user.name rolad-lab && git config user.email noreply@github.com && git add -A && git commit -qm "live ' + ID + '"');
    sh(`git push -q -f "https://x-access-token:${process.env.LIVE_TOKEN}@github.com/${process.env.LIVE_REPO}.git" HEAD:refs/heads/lab-${ID}`); } catch { console.log('live snapshot push failed'); } }
function report(partial) {
const ok = jobs.filter(j => j.r && !j.r.stalled); const nStalled = jobs.filter(j => j.r && j.r.stalled).length, nNoResult = jobs.filter(j => j.done && !j.r).length; const pts = (r) => r.winner === 'me' ? 1 : r.winner === 'opp' ? 0 : 0.5;
const t1 = (r, who) => { const l = (r.log || []).find(x => x.startsWith(`T1 ${who}:`) || x.startsWith(`T2 ${who}:`)); const m = l && /board ([\d.]+)/.exec(l); return m ? +m[1] : null; };
for (const j of ok) { j.myT1 = j.side === 'first' ? t1(j.r, 'you') : null; j.oppT1 = j.side === 'second' ? t1(j.r, 'opp') : null; j.p = pts(j.r); }
fs.mkdirSync('results', { recursive: true }); fs.writeFileSync(`results/${ID}.json`, JSON.stringify(ok.map(j => ({ arm: j.arm, board: t.boardVars ? (j.seed - 700) % t.boardVars + 1 : 1, opp: j.opp, side: j.side, rep: j.rep, seed: j.seed, p: j.p, myT1: j.myT1, oppT1: j.oppT1, how: j.r.how, turns: j.r.turns, lp: j.r.lp, hand: j.r.hand, log: j.r.log, ...(j.r.states ? { states: j.r.states } : {}), ...(j.r.oppActs ? { oppActs: j.r.oppActs } : {}) })))) ;
const pc = (x) => isNaN(x) ? '-' : (100 * x).toFixed(0) + '%'; const avg = (a) => a.length ? a.reduce((s, x) => s + x, 0) / a.length : NaN;
let md = `# Step 1 calibration ${ID}${partial ? ` — PARTIAL, ${ok.length} of ${jobs.length} games so far` : ''}\n${new Date().toISOString()} · deck ${DECK} · ${N} deals per opponent and side, each played twice (only the search seed differs) · ${MIN}/${OMIN} min per turn, ${T1} min on each first turn · up to ${TURNS} turns · ${nNoResult} games gave no result, ${nStalled} stalled mid-turn (left out)\n\n`;
// 1. noise
const pairs = []; for (const a of ok.filter(j => j.rep === 1)) { const b = ok.find(x => x.rep === 2 && x.opp === a.opp && x.side === a.side && x.seed === a.seed && x.arm === a.arm); if (b) pairs.push([a, b]); }
const flip = avg(pairs.map(([a, b]) => a.p !== b.p ? 1 : 0)); const d = pairs.map(([a, b]) => a.p - b.p); const sd = Math.sqrt(avg(d.map(x => x * x)));
const detect = (n) => 2 * sd / Math.sqrt(n);
md += `## 1. Noise (same deal, only search randomness differs)\n- Result flips on ${pc(flip)} of ${pairs.length} replayed deals\n- Smallest real edge a paired test can see (2 standard errors): ${pc(detect(240))} with 240 games per version, ${pc(detect(480))} with 480, ${pc(detect(960))} with 960\n\n`;
// 2. endings
const how = {}; for (const j of ok) { const k = /^ahead/.test(j.r.how) ? 'judged at turn limit (board score)' : j.r.how === 'turn limit' ? 'undecided at turn limit' : j.r.how; how[k] = (how[k] || 0) + 1; }
md += `## 2. How games ended\n${Object.entries(how).map(([k, v]) => `- ${k}: ${v} (${pc(v / ok.length)})`).join('\n')}\n- Average game length: ${avg(ok.map(j => j.r.turns)).toFixed(1)} turns\n\n`;
// 3. score vs result
const bucket = (rows, key) => { const B = [[0, 4], [4, 7], [7, 10], [10, 13], [13, 99]]; return B.map(([lo, hi]) => { const r = rows.filter(j => j[key] != null && j[key] >= lo && j[key] < hi); return `| ${lo}–${hi === 99 ? '+' : hi} | ${r.length} | ${pc(avg(r.map(j => j.p)))} |`; }).join('\n'); };
const corr = (rows, key) => { const r = rows.filter(j => j[key] != null); const x = r.map(j => j[key]), y = r.map(j => j.p); const mx = avg(x), my = avg(y);
  const c = x.reduce((s, v, i) => s + (v - mx) * (y[i] - my), 0), vx = Math.sqrt(x.reduce((s, v) => s + (v - mx) ** 2, 0)), vy = Math.sqrt(y.reduce((s, v) => s + (v - my) ** 2, 0)); return vx && vy ? (c / vx / vy).toFixed(2) : '-'; };
md += `## 3. Does the board score predict wins?\nGoing first — your turn-1 board score vs your win rate (correlation ${corr(ok.filter(j => j.side === 'first'), 'myT1')}):\n\n| your T1 score | games | win rate |\n|---|---|---|\n${bucket(ok.filter(j => j.side === 'first'), 'myT1')}\n\n`;
md += `Going second — the opponent's turn-1 board score vs your win rate (correlation ${corr(ok.filter(j => j.side === 'second'), 'oppT1')}; should be negative):\n\n| their T1 score | games | your win rate |\n|---|---|---|\n${bucket(ok.filter(j => j.side === 'second'), 'oppT1')}\n\n`;
// 4. plausibility
md += `## 4. Win rates (are the opponents playing like real decks?)\n| opponent | going first | going second |\n|---|---|---|\n`;
for (const o of OPPS) md += `| ${o} | ${pc(avg(ok.filter(j => j.opp === o && j.side === 'first').map(j => j.p)))} | ${pc(avg(ok.filter(j => j.opp === o && j.side === 'second').map(j => j.p)))} |\n`;
md += `\n## By hold threshold (opponent saves answers for your cards worth >= this)\n| arm | opponent | side | games | your win rate | their activations per game | archetype activations per game |\n|---|---|---|---|---|---|---|\n`;
const STAPLE = /Ash Blossom|Effect Veiler|Infinite Impermanence|Droll|Ghost Ogre|Mulcharmy|S:P Little Knight|Dominus/;
for (const arm of ARMS) for (const o of OPPS) for (const side of SIDES) { const g = ok.filter(j => j.arm === arm && j.opp === o && j.side === side); md += `| ${arm} | ${o} | ${side} | ${g.length} | ${pc(avg(g.map(j => j.p)))} | ${avg(g.map(j => (j.r.oppActs || []).length)).toFixed(1)} | ${avg(g.map(j => (j.r.oppActs || []).filter(n => !STAPLE.test(n)).length)).toFixed(1)} |\n`; }
md += `| **all** | **${pc(avg(ok.filter(j => j.side === 'first').map(j => j.p)))}** | **${pc(avg(ok.filter(j => j.side === 'second').map(j => j.p)))}** |\n\n`;
md += `Opponent's own turn-1 board when they go first: average ${avg(ok.filter(j => j.oppT1 != null).map(j => j.oppT1)).toFixed(1)} (for reference, your average going first: ${avg(ok.filter(j => j.myT1 != null).map(j => j.myT1)).toFixed(1)})\n\n`;
md += `## Games with no result (first 3 error tails)\n${jobs.filter(j => j.done && !j.r).slice(0, 3).map(j => '- ' + (j.err || 'empty output').replace(/\s+/g, ' ').slice(-200)).join('\n')}\n\n`;
md += `## Sample games to check by eye\n`;
for (const o of OPPS) for (const side of ['first', 'second']) { const j = ok.find(x => x.opp === o && x.side === side && x.rep === 1); if (j) md += `\n**${o}, you ${side}, hand ${(j.r.hand || []).join(', ')}** → ${j.p === 1 ? 'WIN' : j.p === 0 ? 'LOSS' : 'undecided'} (${j.r.how}, turn ${j.r.turns}, LP ${j.r.lp.join(' / ')})\n${(j.r.log || []).map(l => '- ' + l).join('\n')}\n`; }
if (ARMS.length === 2) { const [A0, A1] = ARMS; const pr = []; for (const a of ok.filter(j => j.arm === A0)) { const b = ok.find(x => x.arm === A1 && x.opp === a.opp && x.side === a.side && x.seed === a.seed && x.rep === a.rep); if (b) pr.push(a.p - b.p); }
  const m = avg(pr), se = Math.sqrt(avg(pr.map(x => (x - m) ** 2)) / Math.max(1, pr.length - 1));
  md += `\n## Paired comparison: ${A0} minus ${A1}\n- ${pr.length} paired games · difference ${(100 * m).toFixed(1)} pts · standard error ${(100 * se).toFixed(1)} · ${Math.abs(m) > 2 * se ? 'REAL difference (over 2 SE)' : 'not distinguishable from noise'}\n`;
  for (const o of OPPS) { const q = []; for (const a of ok.filter(j => j.arm === A0 && j.opp === o)) { const b = ok.find(x => x.arm === A1 && x.opp === o && x.side === a.side && x.seed === a.seed && x.rep === a.rep); if (b) q.push(a.p - b.p); } md += `- ${o}: ${(100 * avg(q)).toFixed(1)} pts over ${q.length}\n`; } }
if (t.boardVars) { md += `\n## By opponent board variant\n| opponent | board | games | your win rate |\n|---|---|---|---|\n`; for (const o of OPPS) for (let v = 1; v <= t.boardVars; v++) { const g = ok.filter(j => j.opp === o && (j.seed - 700) % t.boardVars + 1 === v); md += `| ${o} | ${v} | ${g.length} | ${pc(avg(g.map(j => j.p)))} |\n`; } }
fs.mkdirSync('reports', { recursive: true }); fs.writeFileSync(`reports/${ID}.md`, md); return md; }
await poolDyn(jobs, Math.max(1, os.cpus().length - 1), async (j, remote) => { let o = null;
  if (remote) { const r = await runRemote('fullgame.mjs', args(j), { files: [t.deckArms ? j.arm : DECK, `decks/${j.opp}.ydk`, `data/choke-${j.opp}.json`, `data/deckrules/${j.opp}.json`, 'data/opp-boards.json', 'data/choke-final-br.json', ...(t.evalArms || t.learnedBoth ? [t.valueModel || 'data/value-v0.json'] : []), ...(t.modelArms ? [...new Set([...Object.values(t.modelArms), t.oppModel])] : [])], est: LIM * 0.5, timeoutMs: (LIM + 5) * 60000 }); o = r && r.stdout; }
  if (!o) o = await local(j); const m = /GAME (.*)/.exec(o || ''); j.r = m ? JSON.parse(m[1]) : null; j.done = true; if (!j.r) j.err = (o || '').slice(-300); if (++done % 20 === 0) { console.log(`progress ${done}/${jobs.length}`); try { report(true); live(false); } catch (e) { console.log('partial report failed ' + e); } } });
console.log(report(false)); process.exit(0);
