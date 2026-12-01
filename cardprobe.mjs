// Card probe (Belal, Nov 30: replace the invented board score with one the engine measures).
// For one card X: X alone on the defender's side (field, or hand for hand traps), the defender also holds plain fodder;
// a real meta deck (prober) takes its first turn with a greedy "do everything" policy; the defender answers with every interruption it has.
// Counts how many times X actually activated during the prober's turn. Averaged over several prober decks and hands.
// node cardprobe.mjs '<json>'  { card: 'Name', place: 'field'|'hand'|'set', probes: [{ opp: 'o_toon', seed: 1 }, ...], maxActs: 25 }
// prints PROBE { card, place, n, acts: [per probe], avg }
import fs from 'fs';
import { parseYdk, findCard, name, cardDB } from './src/cards.mjs'; import * as E from './src/engine.mjs'; import { autoAdvance } from './src/auto.mjs';
process.env.CANON = '1'; process.env.LIGHT = '1';
const t = JSON.parse(process.argv[2]);
const codeOf = (n) => { const c = findCard(n); return Array.isArray(c) ? c[0] : c; };
const X = t.board ? null : (t.code ?? codeOf(t.card)); const D = cardDB().data; const info = (X && D.get(X)) || {}; const TY = info.type || 0;
const FODDER = codeOf('Blue-Eyes White Dragon');
const rng = (s) => { let x = (s >>> 0) || 1; return () => (x = (x * 1664525 + 1013904223) >>> 0) / 4294967296; };
const shuf = (arr, r) => { const a = arr.slice(); for (let k = a.length - 1; k > 0; k--) { const j = Math.floor(r() * (k + 1)); [a[k], a[j]] = [a[j], a[k]]; } return a; };
const MON = 0x1, SPELL = 0x2, TRAP = 0x4, CONT = 0x20000, FIELD = 0x80000, LINK = 0x4000000, EXTRA_T = 0x40 | 0x2000 | 0x800000 | LINK; // fusion, synchro, xyz, link
function preset(place) {
  if (t.board) return t.board.map(b => ({ ...b, code: b.code ?? codeOf(b.card) }));
  if (place === 'hand') return [{ code: X, loc: 'HAND' }];
  if (TY & MON) return [{ code: X, loc: 'MZONE', seq: (TY & LINK) ? 5 : 2, pos: 'FACEUP_ATTACK' }];
  if (TY & FIELD) return [{ code: X, loc: 'FZONE', seq: 0, pos: 'FACEUP' }];
  if ((TY & CONT) && (TY & SPELL)) return [{ code: X, loc: 'SZONE', seq: 2, pos: 'FACEUP' }];
  return [{ code: X, loc: 'SZONE', seq: 2, pos: 'FACEDOWN' }]; // traps and quick-plays set
}
const pseat = (S) => S.pending ? E.seatOf(S.game, S.pending.player) : -1;
async function probe(p, place) {
  const OPP = parseYdk(fs.readFileSync(`decks/${p.opp}.ydk`, 'utf8'));
  const opp = shuf(OPP.main, rng(p.seed * 7919 + 13));
  const mine = Array(40).fill(FODDER);
  const game = { id: 'probe', seed: String(p.seed + 11), first: 1, lab: true,
    seats: { 0: { name: 'A', deck: { main: mine, extra: [], side: [] }, hand: mine.slice(0, 5) }, 1: { name: 'o', deck: { ...OPP, main: opp }, hand: opp.slice(0, 5) } },
    responses: [], cursor: { 0: 0, 1: 0 }, goldfish: [0], bot: {}, script: { 0: ['any'] }, stopAfterTurn: null, preset: { 0: preset(place) } };
  E.resetLib(); const S = autoAdvance(await E.simulate(game));
  const used = new Map(); let acts = 0;
  for (let i = 0; i < 3000 && S.pending && !S.ended && S.turn === 1; i++) {
    autoAdvance(S); if (!S.pending || S.ended || S.turn !== 1) break; if (pseat(S) !== 1) break;
    const d = E.decision(S, 1); if (!d || !d.options.length) break; let j = -1;
    if (S.pending.type === E.M.SELECT_IDLECMD) {
      const ok = (o) => /^(Activate|Special Summon|Normal Summon|Link Summon|Synchro Summon|Xyz Summon|Fusion Summon|Pendulum Summon)/.test(o.label) && (used.get(o.label) || 0) < 2;
      if (acts < (t.maxActs ?? 25)) j = d.options.findIndex(ok);
      if (j < 0) j = d.options.findIndex(o => /^Go to End Phase/.test(o.label)); if (j >= 0 && j === d.options.findIndex(ok)) { used.set(d.options[j].label, (used.get(d.options[j].label) || 0) + 1); acts++; }
    } else { j = d.options.findIndex(o => /^Yes$/.test(o.label)); if (j < 0) j = d.options.findIndex(o => !/^(Pass|No|Cancel)\b/.test(o.label)); if (j < 0) j = 0; }
    const o = d.options[j];
    if (o.resp === undefined || d.kind === 'multi' || d.kind === 'sum' || d.kind === 'unselect') { const txt = Array.from({ length: Math.max(1, d.min || 1) }, (_, k) => k + 1).join(' '); const a = E.answer(S, 1, txt); if (!a || !a.resps) break; let bad = false; for (const r of a.resps) if (!E.push(S, { seat: 1, resp: r.resp, label: r.label })) { bad = true; break; } if (bad) break; }
    else if (!E.push(S, { seat: 1, resp: o.resp, label: o.label })) break;
  }
  if (t.board) { const hits = S.game.responses.filter(e => e.seat === 0 && typeof e.label === 'string' && /^Activate /.test(e.label) && !/Blue-Eyes White Dragon/.test(e.label)); return { hits: hits.length, oppActs: acts, what: hits.map(e => e.label.slice(9, 60)) }; }
  const nm = name(X); return { hits: S.game.responses.filter(e => e.seat === 0 && typeof e.label === 'string' && e.label.startsWith('Activate ' + nm)).length, oppActs: acts };
}
const place = t.place || 'field'; const res = [];
for (const p of t.probes) { try { res.push(await probe(p, place)); } catch (e) { res.push({ hits: null, err: String(e).slice(0, 80) }); } }
const ok = res.filter(r => r.hits != null);
console.log('PROBE ' + JSON.stringify({ card: X ? name(X) : 'board', what: t.board ? res.map(r => r.what) : undefined, place, n: ok.length, acts: res.map(r => r.hits), oppActs: res.map(r => r.oppActs), avg: ok.length ? ok.reduce((s, r) => s + (t.board ? r.hits : Math.min(3, r.hits)), 0) / ok.length : null }));
process.exit(0);
