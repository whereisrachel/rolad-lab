// crt.mjs (Dec 2) — creativity check: can the search find the Fiendsmith bridge (Nov 28 designed line, board ~8.5-9.1;
// plain search then 6.2-6.7) on its own? Fixed hands, deepw with NO hints (hints also carry the designed lines), several seeds
// and budgets. Reports board value and whether the line used the bridge pieces (Lurrie, Duke of Demise, Sequence, Purification).
// node crt.mjs '{"id":"crt1","deck":"decks/final-br.ydk","seeds":[1,2,3,4],"minutes":[5,15]}'
import fs from 'fs'; import { runNode, poolDyn } from './src/remote.mjs';
const t = JSON.parse(process.argv[2]); const ID = t.id;
const HANDS = t.hands || {
  'Engraver + Ash + Ash': ['Fiendsmith Engraver', 'Ash Blossom & Joyous Spring', 'Ash Blossom & Joyous Spring', 'Infinite Impermanence', 'Dark Magical Circle'],
  'Engraver + Ash + Griffoh': ['Fiendsmith Engraver', 'Ash Blossom & Joyous Spring', 'Griffoh', 'Infinite Impermanence', 'Dark Magical Circle'],
  "Tract + Ash + Ash": ["Fiendsmith's Tract", 'Ash Blossom & Joyous Spring', 'Ash Blossom & Joyous Spring', 'Infinite Impermanence', 'Dark Magical Circle'] };
const MARK = { Lurrie: /Fabled Lurrie/, Duke: /Duke of Demise/, Sequence: /Fiendsmith's Sequence/, Purification: /Purification Power Patron/, Medicurius: /Medicurius/ };
const jobs = []; for (const [hn, hand] of Object.entries(HANDS)) for (const mn of t.minutes || [5, 15]) for (const s of t.seeds || [1, 2, 3, 4]) jobs.push({ hn, hand, mn, s });
const out = [];
// Dec 2 explore mode (t.explore = K): after the plain search, K more searches each pushed to include one card effect the plain
// line never used (deepw mustUse, +3 during the search only, the reported board excludes it); keep the best real board.
// No designed knowledge: the candidates are simply the list's cards not in the line, Extra Deck first.
import { parseYdk, name as cname } from './src/cards.mjs';
const DK = parseYdk(fs.readFileSync(t.deck, 'utf8')); const esc = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const deepOne = async (j, extra, tag) => { const rawOut = `data/tmp-crt-${j.hn.replace(/\W+/g, '')}-${j.mn}-${j.s}-${tag}.json`;
  await runNode('deepw.mjs', { deck: t.deck, hand: j.hand, minutes: extra.minutes || j.mn, seed: 900 + j.s, sseed: j.s, hints: false, rawOut, ...(t.deepw || {}), ...extra }, { remote: true, files: [t.deck], outputs: [rawOut], heap: 3000, timeoutMin: (extra.minutes || j.mn) * 3 + 15, est: (extra.minutes || j.mn) + 2 });
  try { return JSON.parse(fs.readFileSync(rawOut, 'utf8')); } catch { return null; } };
await poolDyn(jobs, 1, async (j) => {
  let r = await deepOne(j, {}, 'plain'); const plainV = r ? r.v : null; let via = 'plain';
  if (t.explore && r) { const used = (r.raw || []).map(e => e.label || '').join(' | ');
    const names = [...new Set([...DK.extra, ...DK.main].map(c => cname(c)))].filter(n => n && !used.includes(n)).slice(0, t.explore);
    // Dec 3: probes in batches (crt3 died at 54 min, exit 143: ~30 probes per hand at once; pieces the busy hub didn't take within 3 min
    // were pulled back and run on the coordinator all together -> out of memory). Batches of t.exploreBatch (default 4).
    const probes = []; const BS = t.exploreBatch || 4; for (let b = 0; b < names.length; b += BS) probes.push(...await Promise.all(names.slice(b, b + BS).map((n, i) => deepOne(j, { mustUse: esc(n), minutes: t.exploreMin || 3 }, 'x' + (b + i)).then(q => q && { q, n }))));
    for (const p of probes) if (p && p.q && p.q.v > (r ? r.v : -1) + 1e-9) { r = p.q; via = p.n; } }
  const labels = r ? (r.raw || []).filter(e => e.seat === 0 && e.label).map(e => e.label).join(' || ') : '';
  out.push({ hand: j.hn, minutes: j.mn, seed: j.s, v: r ? r.v : null, plain: plainV, via, marks: Object.keys(MARK).filter(k => MARK[k].test(labels)), steps: r ? (r.raw || []).filter(e => e.seat === 0 && !e.auto && e.label).length : 0 });
  console.log(`${out.length}/${jobs.length}`);
});
fs.mkdirSync('reports', { recursive: true }); fs.mkdirSync('results', { recursive: true }); fs.writeFileSync(`results/${ID}.json`, JSON.stringify(out));
let md = `# Creativity check ${ID}\n${new Date().toISOString()} · deepw, no hints, ${t.deck}\nTarget: designed bridge line ~8.5–9.1; plain search on Nov 28: 6.2–6.7.\n\n| hand | minutes | boards (each seed) | average | bridge pieces used |\n|---|---|---|---|---|\n`;
for (const hn of Object.keys(HANDS)) for (const mn of t.minutes || [5, 15]) { const g = out.filter(x => x.hand === hn && x.minutes === mn).sort((a, b) => a.seed - b.seed);
  const vs = g.map(x => x.v == null ? '-' : x.v.toFixed(2)); const ok = g.filter(x => x.v != null); const avg = ok.reduce((a, x) => a + x.v, 0) / Math.max(1, ok.length);
  const mk = {}; for (const x of g) for (const m of x.marks) mk[m] = (mk[m] || 0) + 1;
  md += `| ${hn} | ${mn} | ${vs.join(', ')} | ${avg.toFixed(2)} | ${Object.entries(mk).map(([k, n]) => `${k} ${n}/${g.length}`).join(', ') || 'none'} |${t.explore ? ` plain ${g.map(x => x.plain == null ? '-' : x.plain.toFixed(2)).join(', ')}; found via ${[...new Set(g.map(x => x.via))].join(', ')} |` : ''}\n`; }
fs.writeFileSync(`reports/${ID}.md`, md); console.log(md);
