// oppkeep.mjs (Dec 3) — keep the better line per opponent hand. Merges freshly searched opponent lines into the opponent line
// library: for every deal seed, the stored line and the new line are both scored by the CURRENT learned judge (oppjudge.mjs, from
// the end board each line recorded) and the higher one stays. Lines from before Dec 3 have no recorded end board (judged by
// hand-written rules) and are replaced by any new line. Every kept line is re-scored, so library averages track the newest model.
// node oppkeep.mjs '{"lib":"../sp/opplib.json","seedLib":"data/opplib-700.json","fresh":"results/opp-r1.json","model":"data/sp-candidate.json","out":"../sp/opplib.json"}'
import fs from 'fs'; import path from 'path';
import { loadValue, rolHands, scoreOpp } from './src/oppjudge.mjs';
const t = JSON.parse(process.argv[2]);
const read = (f) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return null; } };
const lib = read(t.lib) || read(t.seedLib) || {}; const fresh = read(t.fresh) || {};
const VM = loadValue(t.model); const R = rolHands(t.vsDeck || 'decks/final-br.ydk'); const tag = path.basename(t.model);
const key = (d) => path.basename(d, '.ydk'); // 'o_toon'
const score = (d, r) => (r && r.end && r.end.side) ? scoreOpp(VM, r.end.side, r.end.hw, key(d), R, r.end.turn || 1) : -Infinity;
const sum = {};
for (const d of new Set([...Object.keys(lib), ...Object.keys(fresh)])) {
  const by = new Map((lib[d] || []).map(r => [r.seed, r])); let replaced = 0, kept = 0, added = 0;
  for (const r of fresh[d] || []) { const o = by.get(r.seed); const sn = score(d, r);
    if (!o) { by.set(r.seed, r); added++; continue; }
    if (sn > score(d, o)) { by.set(r.seed, r); replaced++; } else kept++; }
  const L = [...by.values()].sort((a, b) => a.seed - b.seed);
  for (const r of L) { const s = score(d, r); if (Number.isFinite(s)) { r.v = +s.toFixed(3); r.judge = tag; } }
  lib[d] = L; const judged = L.filter(r => r.judge === tag);
  sum[key(d)] = { lines: L.length, judged: judged.length, replaced, kept, added, avg: judged.length ? +(judged.reduce((a, r) => a + r.v, 0) / judged.length).toFixed(2) : null };
}
fs.writeFileSync(t.out || t.lib, JSON.stringify(lib));
console.log('OPPKEEP ' + JSON.stringify(sum));
