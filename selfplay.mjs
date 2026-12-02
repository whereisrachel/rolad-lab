// selfplay.mjs (Dec 2) — one round of the automatic self-improvement loop (run by .github/workflows/selfplay.yml).
// State lives on branch `selfplay` (checked out at t.sp): state.json, models/, lines/, data/ (every game with board snapshots), reports/.
// Round: (1) going-first lines for this round's fresh deals (mklib), (2) candidate vs best, same deals, both sides, 4 opponents
// × 3 boards, opponent plays with the best model (calib3 modelArms), (3) promote the candidate if it wins by > 2 standard errors,
// (4) retrain a new candidate on all games so far (learn/retrain.py), (5) write the round report. Set "paused": true in state.json to stop.
import fs from 'fs'; import path from 'path'; import { execFileSync, spawnSync } from 'child_process';
const t = JSON.parse(process.argv[2] || '{}'); const SP = path.resolve(t.sp || '../sp'); const N = t.n ?? 40;
const S = JSON.parse(fs.readFileSync(path.join(SP, 'state.json'), 'utf8'));
if (S.paused) { console.log('self-play paused (state.json)'); process.exit(0); }
const R = (S.round || 0) + 1, s0 = S.nextS0, ID = `sp${R}`; const log = []; const say = (x) => { console.log(x); log.push(x); };
const run = (args, label) => { const r = spawnSync('node', ['--no-warnings', '--max-old-space-size=3000', ...args], { stdio: 'inherit', timeout: 300 * 60000 }); if (r.status !== 0) say(`${label} exited ${r.status}`); };
say(`# Self-play round ${R} — ${new Date().toISOString()}`); say(`- deals ${s0}–${s0 + N - 1}; candidate ${S.candidate} vs best ${S.best}`);
// 1. lines
run(['mklib.mjs', JSON.stringify({ id: `${ID}-lines`, decks: [S.deck], s0, n: N, minutes: 5 })], 'mklib');
const L = (JSON.parse(fs.readFileSync(`results/${ID}-lines.json`, 'utf8'))[S.deck]) || [];
fs.mkdirSync(path.join(SP, 'lines'), { recursive: true }); fs.writeFileSync(path.join(SP, 'lines', `${ID}.json`), JSON.stringify(L));
say(`- going-first lines: ${L.length}, average board ${(L.reduce((a, x) => a + x.v, 0) / Math.max(1, L.length)).toFixed(2)}`);
fs.writeFileSync('data/sp-lines.json', JSON.stringify({ cand: L, best: L }));
// 1b. opponent lines (Dec 2): each opponent deck searches its own turn 1 for the same deals (judged by its deck rules), so going
// second we face real searched boards for random hands instead of 3 hand-written boards. Falls back to the boards if it fails.
let OPPLIB = null; if (S.oppLines !== false) { const od = S.opps.map(o => `decks/${o}.ydk`); const rulesFor = Object.fromEntries(S.opps.map(o => [`decks/${o}.ydk`, `data/deckrules/${o}.json`]));
  run(['mklib.mjs', JSON.stringify({ id: `${ID}-opp`, decks: od, s0, n: N, minutes: 3, rulesFor })], 'mklib opp');
  try { const O = JSON.parse(fs.readFileSync(`results/${ID}-opp.json`, 'utf8')); const ok = od.every(d => (O[d] || []).length >= N * 0.8);
    if (ok) { fs.writeFileSync('data/sp-opplines.json', JSON.stringify(O)); fs.writeFileSync(path.join(SP, 'lines', `${ID}-opp.json`), JSON.stringify(O)); OPPLIB = 'data/sp-opplines.json'; }
    say(`- opponent lines: ${od.map(d => `${d.replace(/^decks\/o_|\.ydk$/g, '')} ${(O[d] || []).length} (avg ${((O[d] || []).reduce((a, x) => a + x.v, 0) / Math.max(1, (O[d] || []).length)).toFixed(1)})`).join(', ')}${ok ? '' : ' — too few, using the preset boards'}`); }
  catch (e) { say('- opponent lines failed, using the preset boards'); } }
for (const k of ['candidate', 'best']) fs.copyFileSync(path.join(SP, 'models', S[k]), `data/sp-${k}.json`);
// 2. candidate vs best
run(['calib3.mjs', JSON.stringify({ id: ID, deck: S.deck, modelArms: { cand: 'data/sp-candidate.json', best: 'data/sp-best.json' }, oppModel: 'data/sp-best.json',
  libDealsArms: 'data/sp-lines.json', ...(OPPLIB ? { oppLib: OPPLIB } : {}), s0, thr: 2.6, boardVars: 3, opps: S.opps, sides: ['second', 'first'], n: N, min: 0.5, omin: 0.5, t1: 2, turns: 10, fair: true })], 'calib3');
const G = JSON.parse(fs.readFileSync(`results/${ID}.json`, 'utf8'));
fs.mkdirSync(path.join(SP, 'data'), { recursive: true }); fs.writeFileSync(path.join(SP, 'data', `${ID}.json`), JSON.stringify(G));
const idx = new Map(G.map(g => [`${g.arm}|${g.opp}|${g.side}|${g.seed}|${g.rep}`, g.p]));
const pairs = (f) => G.filter(g => g.arm === 'cand' && f(g) && idx.has(`best|${g.opp}|${g.side}|${g.seed}|${g.rep}`)).map(g => g.p - idx.get(`best|${g.opp}|${g.side}|${g.seed}|${g.rep}`));
const stat = (d) => { const m = d.reduce((a, b) => a + b, 0) / Math.max(1, d.length); const se = Math.sqrt(d.reduce((a, x) => a + (x - m) ** 2, 0) / Math.max(1, d.length - 1) / Math.max(1, d.length)); return { n: d.length, m, se }; };
const all = stat(pairs(() => true)); const pct = (x) => (100 * x).toFixed(1);
say(`- games ${G.length}; candidate − best: ${pct(all.m)} pts, standard error ${pct(all.se)} (${all.n} pairs)`);
for (const side of ['first', 'second']) { const s = stat(pairs(g => g.side === side)); const w = (a) => { const x = G.filter(g => g.arm === a && g.side === side); return pct(x.reduce((q, g) => q + g.p, 0) / Math.max(1, x.length)); };
  say(`  - going ${side}: candidate ${w('cand')}% vs best ${w('best')}% (paired ${pct(s.m)}, SE ${pct(s.se)})`); }
for (const o of S.opps) { const s = stat(pairs(g => g.opp === o)); say(`  - ${o}: ${pct(s.m)} pts (SE ${pct(s.se)})`); }
// 3. promote
const promote = all.n >= 200 && all.m > 2 * all.se; if (promote) { S.best = S.candidate; say(`- PROMOTED: ${S.candidate} is the new best model`); } else say('- kept the current best model');
S.history = [...(S.history || []), { round: R, candidate: S.candidate, diff: +pct(all.m), se: +pct(all.se), promoted: promote, at: new Date().toISOString() }];
// 4. retrain
const files = fs.readdirSync(path.join(SP, 'data')).filter(f => f.endsWith('.json')).map(f => path.join(SP, 'data', f));
const next = `value-r${R}.json`;
try { const out = execFileSync('python3', ['learn/retrain.py', path.join(SP, 'models', next), ...files], { encoding: 'utf8', timeout: 90 * 60000, maxBuffer: 64 << 20 });
  say(`- retrained on ${files.length} game files: ${out.trim().split('\n').filter(l => /AUC|wrote/.test(l)).join(' · ')}`); S.candidate = next; }
catch (e) { say(`- retrain failed: ${String(e.message || e).slice(0, 300)} — candidate unchanged`); }
// 5. state + report
S.round = R; S.nextS0 = s0 + N;
fs.writeFileSync(path.join(SP, 'state.json'), JSON.stringify(S, null, 1));
fs.mkdirSync(path.join(SP, 'reports'), { recursive: true }); fs.writeFileSync(path.join(SP, 'reports', `round-${R}.md`), log.join('\n') + '\n');
const hist = S.history.map(h => `| ${h.round} | ${h.candidate} | ${h.diff} | ${h.se} | ${h.promoted ? 'yes' : 'no'} | ${h.at.slice(0, 16)} |`).join('\n');
fs.writeFileSync(path.join(SP, 'README.md'), `# Self-play loop\n\nBest model: **${S.best}** · next candidate: ${S.candidate} · rounds: ${S.round} · paused: ${!!S.paused}\n\n| round | candidate | cand − best (pts) | SE | promoted | finished |\n|---|---|---|---|---|---|\n${hist}\n`);
console.log(log.join('\n'));
