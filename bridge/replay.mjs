// Bridge line replayer (from the Nov 28 bridge kit): node bridge/replay.mjs deck.ydk "hand;..." line.txt seed [ash|imperm|droll]
import fs from 'fs'; import path from 'path';
import { parseYdk, findCard, name, ROOT } from '../src/cards.mjs';
import { simulate, push, decision, boardView, answer } from '../src/engine.mjs';
import { autoAdvance } from '../src/auto.mjs';
import { disruption } from '../src/disrupt.mjs';
const [dk, hs, lf, seed, sc] = process.argv.slice(2);
const deck = parseYdk(fs.readFileSync(dk, 'utf8'));
const pool = deck.main.slice();
const hand = hs.split(';').map(x => x.trim()).filter(Boolean).map(x => { const c = findCard(x); const i = pool.findIndex(k => name(k) === name(c)); return pool.splice(i, 1)[0]; });
const SCN = { ash: 'Ash Blossom & Joyous Spring', imperm: 'Infinite Impermanence', droll: 'Droll & Lock Bird' };
const OPPD = parseYdk(fs.readFileSync(path.join(ROOT, 'decks', 'oppHT.ydk'), 'utf8')); const op = OPPD.main.slice(); const oh = [];
for (const t of (sc || '').split(',').filter(Boolean)) { const c = findCard(SCN[t]); const j = op.findIndex(x => name(x) === name(c)); if (j >= 0) oh.push(op.splice(j, 1)[0]); }
const GS = 13039848; while (oh.length < 5) { const j = op.indexOf(GS); oh.push(op.splice(j, 1)[0]); }
// deck order: rest of the deck shuffled by seed
let x = (+seed || 153) >>> 0; const r = () => (x = (x * 1664525 + 1013904223) >>> 0) / 4294967296; for (let k = pool.length - 1; k > 0; k--) { const j = Math.floor(r() * (k + 1)); [pool[k], pool[j]] = [pool[j], pool[k]]; }
const g = { id: 'rp', seed: seed || '153', first: 0, lab: true, seats: { 0: { name: 'A', deck: { ...deck, main: [...hand, ...pool] }, hand }, 1: { name: 'o', deck: { ...OPPD, main: [...oh, ...op] }, hand: oh } }, responses: [], cursor: { 0: 0, 1: 0 }, goldfish: [1], bot: {}, script: { 1: (sc || '').split(',').filter(Boolean) }, stopAfterTurn: null };
const raw = fs.readFileSync(lf, 'utf8').split('\n').map(l => l.replace(/#.*/, '').trim()).filter(Boolean);
const Z = {}; for (const l of raw.filter(l => l.startsWith('@'))) { const [n, z] = l.slice(1).split('='); Z[n] = z.split(','); }
const steps = raw.filter(l => !l.startsWith('@'));
const S = autoAdvance(await simulate(g));
let k = 0, n = 0, why = 'done', log = [];
while (S.pending && !S.ended && n++ < 800) {
  const d = decision(S, 0); if (!d) { why = 'not my decision'; break; }
  const L = d.options.map(o => o.label); let i = -1; const pr = d.prompt || '';
  const zm = pr.match(/^Zone for (.+?) —/); if (zm) { const key = Object.keys(Z).find(n => zm[1].includes(n)); if (key) for (const z of Z[key]) { i = L.findIndex(l => l === 'your ' + z); if (i >= 0) break; } }
  const idle = /^Main Phase: choose/.test(pr);
  while (i < 0 && k < steps.length) { const opt = steps[k].startsWith('?'); const alts = (opt ? steps[k].slice(1) : steps[k]).split('||').map(x => new RegExp(x)); let j = -1; for (const re of alts) { j = L.findIndex(l => re.test(l)); if (j >= 0) break; } if (j >= 0) { i = j; k++; break; } if (opt && idle) { k++; continue; } break; }
  if (i < 0 && idle && k >= steps.length) { why = 'line finished'; break; }
  if (i < 0) { for (const p of [/^Pass/, /face-up Defense/, /^Yes$/, /^Finish selection/, /^your (EMZ-L|M\d|S\d)/]) { i = L.findIndex(l => p.test(l)); if (i >= 0) break; } }
  if (i < 0) { why = 'STUCK at step ' + (k + 1) + ' "' + steps[k] + '" [' + pr + '] :: ' + L.slice(0, 10).join(' / '); break; }
  log.push(L[i]); let ok = false;
  if (d.options[i].resp) ok = push(S, { seat: 0, resp: d.options[i].resp, label: L[i] });
  else { const res = answer(S, 0, String(i + 1)); if (res && !res.error) { if (res.resps) { ok = true; for (const q of res.resps) if (!push(S, { seat: 0, resp: q.resp, label: q.label })) { ok = false; break; } } else if (res.multiStep) ok = true; else if (res.resp) ok = push(S, { seat: 0, resp: res.resp, label: L[i] }); } }
  if (!ok) { why = 'engine rejected ' + L[i]; break; }
  autoAdvance(S);
}
const sc2 = disruption(S, 0, true);
console.log('SCORE', sc2.v.toFixed(2), '|', why, '| steps', k + '/' + steps.length);
if (process.env.V) console.log(log.join('\n'));
