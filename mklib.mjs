// mklib.mjs (Dec 1) — build going-first "guide-like" lines for any list, so two lists can be compared going first on equal terms.
// For each deal seed: the deck is shuffled exactly as fullgame.mjs does (same seed -> same order), the opening 5 are searched with
// deepw.mjs (goldfish, same budget for every list), and the line is stored as a libDeals record { order, extra, gseed, v, steps }.
// node mklib.mjs '{"id":"lib-nofiend","decks":["decks/final-br.ydk","decks/br-nofiend.ydk"],"s0":700,"n":60,"minutes":5}'
// Output: results/<id>.json = { "<deck path>": [records...] } (one list per deck), reports/<id>.md summary.
import fs from 'fs'; import path from 'path'; import { parseYdk } from './src/cards.mjs'; import { runNode, poolDyn } from './src/remote.mjs';
const t = JSON.parse(process.argv[2]); const ID = t.id; const N = t.n ?? 60, S0 = t.s0 ?? 700, MIN = t.minutes ?? 5;
const rng = (s) => { let x = (s >>> 0) || 1; return () => (x = (x * 1664525 + 1013904223) >>> 0) / 4294967296; };
const shuf = (arr, r) => { const a = arr.slice(); for (let k = a.length - 1; k > 0; k--) { const j = Math.floor(r() * (k + 1)); [a[k], a[j]] = [a[j], a[k]]; } return a; };
import { name } from './src/cards.mjs';
fs.mkdirSync('reports', { recursive: true }); fs.mkdirSync('results', { recursive: true }); fs.mkdirSync('decks/tmp-lib', { recursive: true }); fs.mkdirSync('data/tmp-lib', { recursive: true });
// Dec 3: t.judgeFor = { '<deck path>': { model: '<value model json>', as: 'o_toon' } } -> that deck's lines are searched for the board the learned
// model says beats ROLAD most often (oppjudge.mjs), not for a hand-written card list. t.seeds = explicit deal seeds (rotating re-search).
const JF = (d) => (t.judgeFor || {})[d];
const jobs = []; for (const d of t.decks) { const D = parseYdk(fs.readFileSync(d, 'utf8')); for (const s of (t.seeds || Array.from({ length: N }, (_, k) => S0 + k))) jobs.push({ d, D, s }); }
const out = {}; for (const d of t.decks) out[d] = []; let done = 0;
const write = () => { fs.writeFileSync(`results/${ID}.json`, JSON.stringify(out));
  let md = `# Line library ${ID}\n${new Date().toISOString()} · ${N} deals per list (seeds ${S0}–${S0 + N - 1}) · deepw ${MIN} min each, goldfish\n\n| list | lines | average board | under 7 |\n|---|---|---|---|\n`;
  for (const d of t.decks) { const L = out[d]; md += `| ${d} | ${L.length} | ${L.length ? (L.reduce((a, x) => a + x.v, 0) / L.length).toFixed(2) : '-'} | ${L.filter(x => x.v < 7).length} |\n`; }
  fs.writeFileSync(`reports/${ID}.md`, md); };
await poolDyn(jobs, 1, async (j) => {
  const order = shuf(j.D.main, rng(1000 + j.s)); const tag = `${path.basename(j.d, '.ydk')}-${j.s}`;
  const ydk = `decks/tmp-lib/${tag}.ydk`; fs.writeFileSync(ydk, ['#main', ...order, '#extra', ...j.D.extra, '!side', ''].join('\n'));
  const rawOut = `data/tmp-lib/${tag}.json`; const hand = order.slice(0, 5).map(c => name(c));
  let rec = null;
  for (let tries = 0; tries < 2 && !rec; tries++) {
    await runNode('deepw.mjs', { deck: ydk, hand, minutes: MIN, seed: j.s, rawOut, ...(t.hintsFile ? { hintsFile: t.hintsFile } : {}), ...((t.rulesFor || {})[j.d] ? { rules: t.rulesFor[j.d], hints: false } : {}), ...(JF(j.d) ? { valueModel: JF(j.d).model, asOpp: JF(j.d).as, vsDeck: t.vsDeck || 'decks/final-br.ydk', hints: false } : {}), ...(t.deepw || {}) }, { remote: true, files: [ydk, ...(t.hintsFile ? [t.hintsFile] : []), ...((t.rulesFor || {})[j.d] ? [t.rulesFor[j.d]] : []), ...(JF(j.d) ? [JF(j.d).model] : [])], outputs: [rawOut], heap: 3000, timeoutMin: MIN * 3 + 15, est: MIN + 2 });
    try { rec = JSON.parse(fs.readFileSync(rawOut, 'utf8')); } catch {} }
  if (rec) { const steps = (rec.raw || []).filter(e => e.seat === 0 && !e.auto && e.label).map(e => String(e.label).replace(/^(Selected|Zone)\s+/, ''));
    out[j.d].push({ order: rec.order, extra: rec.extra, gseed: rec.seed, v: rec.v, steps, seed: j.s, ...(rec.end ? { end: rec.end, judge: path.basename(rec.judge || '') } : {}) }); }
  done++; if (done % 10 === 0 || done === jobs.length) { write(); console.log(`${done}/${jobs.length}`); } });
for (const d of t.decks) out[d].sort((a, b) => a.seed - b.seed);
write(); console.log(fs.readFileSync(`reports/${ID}.md`, 'utf8'));
