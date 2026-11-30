// Rank lines by how they hold up to hand traps (Belal, Nov 29: "is it finding the best lines?").
// For each hand: candidate lines (given line files + deepw searches with different seeds, and searches that expect Ash / Imperm / Droll),
// then every candidate is played against each hand trap at every point it can hit (opponent picks the point that hurts most; your line adapts),
// score = w.none * board with no hand trap + sum over traps of w[t] * worst board after that trap. The top line keeps its pivots (inline tags).
// node rank.mjs '<json>'  json: { id, deck, hands: [{ name, hand: [5 names], lines: [files] }], seeds: 2, smart: ['ash','imperm'], minutes: 1.5,
//                                  threats: [...], maxK: 30, adapt: 0.75, weights: {...} }
import fs from 'fs'; import path from 'path'; import os from 'os'; import { runNode, poolDyn } from './src/remote.mjs';
const t = JSON.parse(process.argv[2]); const ID = t.id || 'rank';
const TH = t.threats || ['ash', 'imperm', 'nibiru', 'droll', 'ogre', 'belle'];
const W = t.weights || { none: 0.4, ash: 0.15, imperm: 0.15, nibiru: 0.1, droll: 0.07, ogre: 0.07, belle: 0.06 };
const NP = Math.max(1, os.cpus().length - 1), MAXK = t.maxK ?? 30, AD = t.adapt ?? 0.75;
const tmp = path.join('data', 'tmp-rank', ID); fs.mkdirSync(tmp, { recursive: true });
const own = (raw) => (raw || []).filter(e => e.seat === 0 && !e.auto && e.label);
const ACT = /^(Activate|Normal Summon|Special Summon|Link Summon|Synchro Summon)/;
// 1) candidates
const gen = [];
for (const H of t.hands) { for (let s = 1; s <= (t.seeds ?? 2); s++) gen.push({ H, scn: 'none', s }); for (const sc of (t.smart ?? ['ash', 'imperm'])) gen.push({ H, scn: sc, s: 1 }); }
let done = 0; console.log(`rank: ${t.hands.length} hands, ${gen.length} candidate searches`);
await poolDyn(gen, NP, async (g, remote) => { const out = `${tmp}/${g.H.name}-${g.scn}${g.s}.json`.replace(/\\/g, '/');
  const o = await runNode('deepw.mjs', { deck: t.deck, hand: g.H.hand, minutes: t.minutes ?? 1.5, seed: 7, sseed: g.s, scn: g.scn, smart: g.scn !== 'none', learn: false, rawOut: out }, { remote, files: [t.deck], outputs: [out], est: (t.minutes ?? 1.5) + 0.5, heap: 2500, timeoutMin: (t.minutes ?? 1.5) * 3 + 10 });
  try { const x = JSON.parse(fs.readFileSync(out, 'utf8')); if (x && x.raw && x.order) g.file = out; } catch { }
  if (++done % 10 === 0) console.log(`progress cands ${done}/${gen.length}`); });
const cands = []; for (const H of t.hands) { const seen = new Set(); const list = [...(H.lines || []).map(f => ({ f, from: 'given' })), ...gen.filter(g => g.H === H && g.file).map(g => ({ f: g.file, from: g.scn + g.s }))];
  for (const x of list) { let c; try { c = JSON.parse(fs.readFileSync(x.f, 'utf8')); } catch { continue; } const k = JSON.stringify(own(c.raw).map(e => e.label)); if (!own(c.raw).length || seen.has(k)) continue; seen.add(k);
    cands.push({ H, file: x.f, from: x.from, c, nAct: own(c.raw).filter(e => ACT.test(e.label)).length }); } }
// 2) every candidate vs every hand trap at every point
const tasks = []; for (const C of cands) { tasks.push({ C, threat: null, k: 0 }); for (const th of TH) for (let k = 0; k < Math.min(C.nAct, MAXK); k++) tasks.push({ C, threat: th, k }); }
console.log(`rank: ${cands.length} candidates, ${tasks.length} pieces`); done = 0;
await poolDyn(tasks, NP, async (x, remote) => { const o = await runNode('pivots.mjs', { evalOne: { file: x.C.file, threat: x.threat, k: x.k, minutes: AD } }, { remote, files: [x.C.file], heap: 2500, est: x.threat ? AD + 1 : 0.5, timeoutMin: AD * 2 + 10 });
  const m = /PIVOT (.*)/.exec(o || ''); try { x.z = m ? JSON.parse(m[1]) : null; } catch { x.z = null; } if (++done % 50 === 0) console.log(`progress ${done}/${tasks.length}`); });
// 3) score
const out = {};
for (const H of t.hands) { const res = [];
  for (const C of cands.filter(c => c.H === H)) { const mine = tasks.filter(x => x.C === C); const nz = mine.find(x => !x.threat); const none = nz && nz.z && nz.z.v != null ? +(+nz.z.v).toFixed(2) : 0;
    const threats = {}, worst = {}; let ev = W.none * none;
    for (const th of TH) { const by = new Map(); for (const x of mine.filter(x => x.threat === th && x.z && x.z.hit)) { const cur = by.get(x.z.nBefore); if (!cur || (x.z.v ?? -1) > (cur.v ?? -1)) by.set(x.z.nBefore, { ...x.z, k: x.k }); }
      threats[th] = [...by.values()].sort((p, q) => p.nBefore - q.nBefore); worst[th] = threats[th].length ? Math.min(none, ...threats[th].map(r => r.v ?? 0)) : none; ev += (W[th] ?? 0) * worst[th]; }
    res.push({ from: C.from, none, worst, ev: +ev.toFixed(3), raw: own(C.c.raw), order: C.c.order, extra: C.c.extra, seed: C.c.seed, hand: C.c.hand || H.hand, pivots: { none, threats } }); }
  res.sort((a, b) => b.ev - a.ev); out[H.name] = { hand: H.hand, best: 0, cands: res }; }
fs.mkdirSync('reports', { recursive: true }); fs.writeFileSync(`reports/${ID}.json`, JSON.stringify(out));
let md = `# Rank ${ID}\n${new Date().toISOString()} · score = ${JSON.stringify(W)} (worst board per hand trap)\n\n`;
for (const [n, r] of Object.entries(out)) { md += `## ${n}\n\n| from | no trap | ${TH.join(' | ')} | score |\n|---|---|${TH.map(() => '---').join('|')}|---|\n`;
  for (const c of r.cands) md += `| ${c.from} | ${c.none} | ${TH.map(x => c.worst[x]).join(' | ')} | ${c.ev} |\n`; md += '\n'; }
fs.writeFileSync(`reports/${ID}.md`, md); console.log(`done -> reports/${ID}.md`);
