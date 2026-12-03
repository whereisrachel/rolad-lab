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
// Dec 3: rounds alternate. 'sp' = improve OUR player (below). 'opp' = improve the OPPONENTS (oppRound): re-search a rotating set of
// opponent hands with the newest learned judge (which board beats ROLAD most often — no hand-written lists), keep the better line per
// hand, then a realism probe: the best model going second against the library. Once our win rate there is no higher than against the
// preset boards (+5 pts), the loop switches itself to the library for going second (state.oppLines = 'lib'). Probe games join the
// training data, so the judge keeps learning which opponent boards actually win.
const MODE = S.oppLearn === false ? 'sp' : (S.lastMode === 'sp' ? 'opp' : 'sp');
if (MODE === 'opp') { await oppRound(); process.exit(0); }
say(`# Self-play round ${R} — ${new Date().toISOString()}`); say(`- deals ${s0}–${s0 + N - 1}; candidate ${S.candidate} vs best ${S.best}`);
// 1. lines
run(['mklib.mjs', JSON.stringify({ id: `${ID}-lines`, decks: [S.deck], s0, n: N, minutes: 5 })], 'mklib');
const L = (JSON.parse(fs.readFileSync(`results/${ID}-lines.json`, 'utf8'))[S.deck]) || [];
fs.mkdirSync(path.join(SP, 'lines'), { recursive: true }); fs.writeFileSync(path.join(SP, 'lines', `${ID}.json`), JSON.stringify(L));
say(`- going-first lines: ${L.length}, average board ${(L.reduce((a, x) => a + x.v, 0) / Math.max(1, L.length)).toFixed(2)}`);
fs.writeFileSync('data/sp-lines.json', JSON.stringify({ cand: L, best: L }));
// 1b. opponent lines: once the loop has switched (state.oppLines === 'lib'), going second uses the self-improving opponent library.
let OPPLIB = null; if (S.oppLines === 'lib' && fs.existsSync(path.join(SP, 'opplib.json'))) { fs.copyFileSync(path.join(SP, 'opplib.json'), 'data/sp-opplib.json'); OPPLIB = 'data/sp-opplib.json'; say('- going second vs the opponent line library (searched boards)'); }
else say('- going second vs the preset boards');
for (const k of ['candidate', 'best']) fs.copyFileSync(path.join(SP, 'models', S[k]), `data/sp-${k}.json`);
// 2. candidate vs best
run(['calib3.mjs', JSON.stringify({ id: ID, deck: S.deck, modelArms: { cand: 'data/sp-candidate.json', best: 'data/sp-best.json' }, oppModel: 'data/sp-best.json',
  libDealsArms: 'data/sp-lines.json', ...(OPPLIB ? { oppLib: OPPLIB, t1opp: 5 } : {}), s0, thr: 2.6, boardVars: 3, opps: S.opps, sides: ['second', 'first'], n: N, min: 0.5, omin: 0.5, t1: 2, turns: 10, fair: true })], 'calib3');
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
const wr = (a, side) => { const x = G.filter(g => g.arm === a && g.side === side); return +pct(x.reduce((q, g) => q + g.p, 0) / Math.max(1, x.length)); };
S.history = [...(S.history || []), { round: R, candidate: S.candidate, diff: +pct(all.m), se: +pct(all.se), promoted: promote, w1best: wr('best', 'first'), w2best: wr('best', 'second'), opp: OPPLIB ? 'lib' : 'preset', at: new Date().toISOString() }];
// 4. retrain
const files = fs.readdirSync(path.join(SP, 'data')).filter(f => f.endsWith('.json')).map(f => path.join(SP, 'data', f));
const next = `value-r${R}.json`;
try { const out = execFileSync('python3', ['learn/retrain.py', path.join(SP, 'models', next), ...files], { encoding: 'utf8', timeout: 90 * 60000, maxBuffer: 64 << 20 });
  say(`- retrained on ${files.length} game files: ${out.trim().split('\n').filter(l => /AUC|wrote/.test(l)).join(' · ')}`); S.candidate = next; }
catch (e) { say(`- retrain failed: ${String(e.message || e).slice(0, 300)} — candidate unchanged`); }
// 5. state + report
S.round = R; S.nextS0 = s0 + N; S.lastMode = 'sp';
fs.writeFileSync(path.join(SP, 'state.json'), JSON.stringify(S, null, 1));
fs.mkdirSync(path.join(SP, 'reports'), { recursive: true }); fs.writeFileSync(path.join(SP, 'reports', `round-${R}.md`), log.join('\n') + '\n');
const hist = S.history.map(h => `| ${h.round} | ${h.candidate} | ${h.diff} | ${h.se} | ${h.promoted ? 'yes' : 'no'} | ${h.at.slice(0, 16)} |`).join('\n');
writeReadme(hist);
console.log(log.join('\n'));

function writeReadme(hist) { hist = hist ?? (S.history || []).map(h => `| ${h.round} | ${h.candidate} | ${h.diff} | ${h.se} | ${h.promoted ? 'yes' : 'no'} | ${h.at.slice(0, 16)} |`).join('\n');
  const re = (S.realism || []).map(x => `| ${x.oppRound} | ${x.judge} | ${x.lines} | ${x.wProbe}% (SE ${x.se}) | ${x.wPreset}% | ${x.switched ? 'yes' : 'no'} | ${x.at.slice(0, 16)} |`).join('\n');
  fs.writeFileSync(path.join(SP, 'README.md'), `# Self-play loop\n\nBest model: **${S.best}** · next candidate: ${S.candidate} · rounds: ${S.round} · opponent rounds: ${S.oppRound || 0} · going second vs: ${S.oppLines === 'lib' ? 'opponent line library' : 'preset boards'} · paused: ${!!S.paused}\n\n## Our player\n\n| round | candidate | cand − best (pts) | SE | promoted | finished |\n|---|---|---|---|---|---|\n${hist}\n\n## Opponents (realism: our going-second win rate vs the library; real-world reference ~41%)\n\n| opp round | judge | lines improved | our win rate vs library | vs preset boards | switched | finished |\n|---|---|---|---|---|---|---|\n${re}\n`); }

async function oppRound() {
  const OR = (S.oppRound || 0) + 1, K = S.oppK ?? 16, P0 = (S.oppPool || {}).s0 ?? 700, PN = (S.oppPool || {}).n ?? 60, PRN = S.probeN ?? 30;
  const seeds = Array.from({ length: K }, (_, k) => P0 + (((OR - 1) * K + k) % PN)); const OID = `opp${OR}`;
  say(`# Opponent round ${OR} — ${new Date().toISOString()}`); say(`- judge ${S.candidate} (newest model); probe player ${S.best}; hands re-searched: seeds ${seeds[0]}–${seeds[seeds.length - 1]} (${K} per deck, ${S.oppMin ?? 6} min each)`);
  for (const k of ['candidate', 'best']) fs.copyFileSync(path.join(SP, 'models', S[k]), `data/sp-${k}.json`);
  const od = S.opps.map(o => `decks/${o}.ydk`);
  const rulesFor = Object.fromEntries(S.opps.map(o => [`decks/${o}.ydk`, `data/deckrules/${o}.json`]));
  const judgeFor = Object.fromEntries(S.opps.map(o => [`decks/${o}.ydk`, { model: 'data/sp-candidate.json', as: o }]));
  run(['mklib.mjs', JSON.stringify({ id: `${OID}-lines`, decks: od, seeds, n: K, minutes: S.oppMin ?? 6, rulesFor, judgeFor })], 'mklib opp');
  const lib = path.join(SP, 'opplib.json');
  const kr = spawnSync('node', ['--no-warnings', 'oppkeep.mjs', JSON.stringify({ lib, seedLib: 'data/opplib-700.json', fresh: `results/${OID}-lines.json`, model: 'data/sp-candidate.json', out: lib })], { encoding: 'utf8', timeout: 30 * 60000, maxBuffer: 64 << 20 });
  let K2 = {}; try { K2 = JSON.parse((kr.stdout.match(/OPPKEEP (.*)/) || [])[1]); } catch { say(`- oppkeep failed: ${(kr.stderr || '').slice(0, 300)}`); }
  for (const [o, x] of Object.entries(K2)) say(`  - ${o}: ${x.lines} lines (${x.judged} judged by the newest model, avg ${x.avg}); this round replaced ${x.replaced}, kept ${x.kept}, added ${x.added}`);
  fs.mkdirSync(path.join(SP, 'lines'), { recursive: true }); try { fs.copyFileSync(`results/${OID}-lines.json`, path.join(SP, 'lines', `${OID}.json`)); } catch {}
  // realism probe: best model going second vs the library (opponents replay their stored line; if our hand trap breaks it they replan for 5 min)
  fs.copyFileSync(lib, 'data/sp-opplib.json'); const ps0 = P0 + (((OR - 1) * PRN) % PN);
  run(['calib3.mjs', JSON.stringify({ id: `${OID}-probe`, deck: S.deck, learnedBoth: true, valueModel: 'data/sp-best.json', oppLib: 'data/sp-opplib.json', s0: ps0, thr: 2.6, arms: [2.6], opps: S.opps, sides: ['second'], n: PRN, min: 0.5, omin: 0.5, t1: 2, t1opp: 5, turns: 10, fair: true })], 'calib3 probe');
  let G = []; try { G = JSON.parse(fs.readFileSync(`results/${OID}-probe.json`, 'utf8')); } catch {}
  fs.mkdirSync(path.join(SP, 'data'), { recursive: true }); if (G.length) fs.writeFileSync(path.join(SP, 'data', `${OID}-probe.json`), JSON.stringify(G));
  const m = G.reduce((a, g) => a + g.p, 0) / Math.max(1, G.length), se = Math.sqrt(m * (1 - m) / Math.max(1, G.length));
  const lastSp = [...(S.history || [])].reverse().find(h => h.w2best != null && h.opp !== 'lib'); const wPreset = lastSp ? lastSp.w2best : 57;
  const wProbe = +(100 * m).toFixed(1); const sw = G.length >= 100 && S.oppLines !== 'lib' && wProbe <= wPreset + 5;
  say(`- probe: ${G.length} games going second vs the library — our win rate ${wProbe}% (SE ${(100 * se).toFixed(1)}); vs preset boards ${wPreset}%; real-world ~41%`);
  for (const o of S.opps) { const x = G.filter(g => g.opp === o); say(`  - ${o}: ${(100 * x.reduce((a, g) => a + g.p, 0) / Math.max(1, x.length)).toFixed(0)}% (${x.length} games)`); }
  if (sw) { S.oppLines = 'lib'; say('- SWITCHED: the library is now at least as tough as the preset boards; self-play rounds use it for going second from now on'); }
  else if (S.oppLines !== 'lib') say('- not switched yet (library boards still easier than the preset boards)');
  S.realism = [...(S.realism || []), { oppRound: OR, judge: S.candidate, lines: Object.values(K2).reduce((a, x) => a + (x.replaced || 0) + (x.added || 0), 0), wProbe, se: +(100 * se).toFixed(1), wPreset, switched: sw, at: new Date().toISOString() }];
  S.oppRound = OR; S.lastMode = 'opp';
  fs.writeFileSync(path.join(SP, 'state.json'), JSON.stringify(S, null, 1));
  fs.mkdirSync(path.join(SP, 'reports'), { recursive: true }); fs.writeFileSync(path.join(SP, 'reports', `opp-round-${OR}.md`), log.join('\n') + '\n');
  writeReadme(); console.log(log.join('\n')); }
