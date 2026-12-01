// Lab coordinator for the card probe (Nov 30): every card in the guide deck and the 6 meta decks, each placement, 18 probe turns
// (6 decks x 3 hands). Output data/cardvalue-measured.json { code: { name, field, hand, set } } and a report.
// node cardprobes.mjs '<json>' { id, items: file, seeds: 3 }
import fs from 'fs'; import os from 'os'; import { spawn } from 'child_process'; import { runRemote, poolDyn } from './src/remote.mjs';
const t = JSON.parse(process.argv[2]); const ID = t.id || 'cardprobe'; const items = JSON.parse(fs.readFileSync(t.items || 'data/probe_items.json', 'utf8'));
const OPPS = ['o_angelechy', 'o_artmage', 'o_elfnote', 'o_elfnote_am', 'o_toon', 'o_typhoon']; const probes = []; for (const o of OPPS) for (let s = 1; s <= (t.seeds ?? 3); s++) probes.push({ opp: o, seed: s * 31 + OPPS.indexOf(o) });
const args = (it) => ({ code: it.code, card: it.card, place: it.place, probes });
const local = (it) => new Promise(ok => { const p = spawn(process.execPath, ['--no-warnings', '--max-old-space-size=2500', 'cardprobe.mjs', JSON.stringify(args(it))], { stdio: ['ignore', 'pipe', 'ignore'] }); let o = ''; p.stdout.on('data', b => o += b); p.on('close', () => ok(o)); });
let done = 0; console.log(`cardprobes ${ID}: ${items.length} pieces x ${probes.length} probe turns`);
await poolDyn(items, Math.max(1, os.cpus().length - 1), async (it, remote) => { let o = null;
  if (remote) { const r = await runRemote('cardprobe.mjs', args(it), { files: OPPS.map(x => `decks/${x}.ydk`), est: 3, timeoutMs: 25 * 60000 }); o = r && r.stdout; }
  if (!o) o = await local(it); const m = /PROBE (.*)/.exec(o || ''); it.r = m ? JSON.parse(m[1]) : null; if (++done % 20 === 0) console.log(`progress ${done}/${items.length}`); });
const out = {}; for (const it of items) { if (!it.r) continue; const k = String(it.code); out[k] ||= { name: it.card }; out[k][it.place] = it.r.avg; out[k][it.place + 'Acts'] = it.r.acts; }
fs.mkdirSync('reports', { recursive: true }); fs.mkdirSync('results', { recursive: true }); fs.writeFileSync(`results/${ID}.json`, JSON.stringify(out));
let md = `# Card probe ${ID}\n${new Date().toISOString()} · each card alone vs ${probes.length} real opponent turns (6 meta decks x ${t.seeds ?? 3} hands) · value = average activations per opponent turn (cap 3) · ${items.filter(i => !i.r).length} pieces failed\n\n| card | field / set | hand |\n|---|---|---|\n`;
for (const [k, v] of Object.entries(out).sort((a, b) => Math.max(b[1].field ?? 0, b[1].set ?? 0, b[1].hand ?? 0) - Math.max(a[1].field ?? 0, a[1].set ?? 0, a[1].hand ?? 0))) md += `| ${v.name} | ${(v.field ?? v.set ?? '-')} | ${v.hand ?? '-'} |\n`;
fs.writeFileSync(`reports/${ID}.md`, md); console.log(md.slice(0, 3000)); process.exit(0);
