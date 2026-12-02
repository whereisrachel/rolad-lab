// Full game (Belal, Nov 24): play a whole game to the end — someone at 0 LP or decked out — instead of scoring one or two turns.
// Each turn the player whose turn it is plans its Main Phase with the line search, not seeing the other player's hand (their face-up
// board is public), follows that plan until a hand card of the other player goes off, then re-plans from there. Then every monster that
// can attack does, and the turn ends. The player who is not taking a turn defends with every interruption (same policy as the other tests).
// node fullgame.mjs '<json>'  json: { deck, opp: 'decks/o_ss_panama.ydk', seed, oppSeed, first: 'opp' | 'me', minutes: 1, oppMinutes: 1, maxTurns: 10 }
// Result line: GAME { winner: 'me' | 'opp' | null, turns, lp: [mine, theirs], how, hand, log }
import fs from 'fs';
import { parseYdk, findCard, name, cardDB } from './src/cards.mjs'; import { loadValue, features, predictRaw } from './src/value.mjs'; import * as E from './src/engine.mjs'; import { autoAdvance } from './src/auto.mjs';
import { searchT1 } from './src/searchplayer.mjs'; import { disruption, setHT } from './src/disrupt.mjs'; import { measured } from './src/measured.mjs';
// Nov 30: t.measured -> board value = max(old ROLAD rules, engine-measured card values) for BOTH players, so opponents know their own good boards
// Dec 1: seats with deck rules (data/deckrules) are valued by their rules' threat + measured staples (cards not in the rules), others as before
let RULES = null; const threatOf = (S2, seat) => { const ru = RULES && RULES[seat]; if (!ru) return null; const me = E.teamOf(S2.game, seat); let v = 0; const seen = new Set();
  for (const loc of [E.L.MZONE, E.L.SZONE]) for (const c of S2.lb.duelQueryLocation(S2.h, { flags: 0x1, controller: me, location: loc }).filter(c => c && c.code)) { const n = name(c.code); if (seen.has(n)) continue; seen.add(n); if (ru.cards[n]) v += ru.cards[n].threat || 0; }
  return v; };
const dsc = (S2, seat) => { const th = threatOf(S2, seat); if (th != null) return th + measured(S2, seat); return t.measured ? Math.max(disruption(S2, seat), measured(S2, seat)) : disruption(S2, seat); };
setHT(0); process.env.CANON = '1'; process.env.LIGHT = '1';
const t = JSON.parse(process.argv[2]);
const ME = parseYdk(fs.readFileSync(t.deck || 'decks/L2-vand3.ydk', 'utf8')), OPP = parseYdk(fs.readFileSync(t.opp || 'decks/o_ss_panama.ydk', 'utf8'));
const rng = (s) => { let x = (s >>> 0) || 1; return () => (x = (x * 1664525 + 1013904223) >>> 0) / 4294967296; };
const shuf = (arr, r) => { const a = arr.slice(); for (let k = a.length - 1; k > 0; k--) { const j = Math.floor(r() * (k + 1)); [a[k], a[j]] = [a[j], a[k]]; } return a; };
let mine = shuf(ME.main, rng(1000 + (t.seed ?? 7)));
if (t.hand) { const h = []; for (const n of t.hand) { const c = findCard(n); const code = Array.isArray(c) ? c[0] : c; const i = mine.findIndex(k => name(k) === name(code)); if (i >= 0) h.push(mine.splice(i, 1)[0]); else h.push(code); } mine = [...h, ...mine]; }
// Nov 30 (calibration 1b): replay a library line exactly — its record's deck order (card codes after the hand) instead of a shuffle
if (Array.isArray(t.order) && t.order.length) mine = t.order.slice(); // full deck order incl. the hand, as stored in the library record (with t.extra and t.gseed it replays the line exactly)
let theirs = shuf(OPP.main, rng(t.oppSeed ?? 1)); if (Array.isArray(t.oppOrder) && t.oppOrder.length) theirs = t.oppOrder.slice(); // Dec 2: opponent line library record
const T1S = (a) => a === 0 ? t.t1steps : t.oppT1steps;
const oppKey = (t.opp || '').replace(/^.*\//, '').replace(/\.ydk$/, '');
if (t.oppRules && fs.existsSync(`data/deckrules/${oppKey}.json`)) RULES = { 1: JSON.parse(fs.readFileSync(`data/deckrules/${oppKey}.json`, 'utf8')) };
// Dec 1: the opponent holds its interruptions for your key cards (value = how much your line loses when that card is stopped, from the hand-trap pivot runs)
let OPPCHOKE = null; if (t.oppRules && fs.existsSync('data/choke-final-br.json')) { const values = JSON.parse(fs.readFileSync('data/choke-final-br.json', 'utf8')); OPPCHOKE = { values, must: ['Medius the Pure', 'Pendulum Treasure', 'Small World', 'Prohibited Power Patron Portal - Terminus', 'Ragged Records of Rites'], thr: t.oppThr ?? 3.0, top: 3.8 }; }
let OPPB = null; if (t.oppBoard && fs.existsSync('data/opp-boards.json')) { const B = (() => { const all = JSON.parse(fs.readFileSync('data/opp-boards.json', 'utf8')); const v = t.oppBoardVar | 0; return (v > 1 && all[oppKey + '#' + v]) || all[oppKey]; })(); if (B) { const cod = (n) => { const c = findCard(n); return Array.isArray(c) ? c[0] : c; };
  OPPB = B.filter(b => b.loc !== 'HAND').map(b => ({ ...b, code: cod(b.card) })); const hc = B.filter(b => b.loc === 'HAND').map(b => cod(b.card));
  for (const c of hc) { const i = theirs.indexOf(c); if (i >= 0) theirs.splice(i, 1); } theirs = [...hc, ...theirs]; } }
// stronger openings (Nov 27): each player's FIRST turn (the combo turn) can get more search time than later turns: t1Minutes {0: me, 1: opp}
const mins = (A, T) => (T <= 2 && t.t1Minutes && t.t1Minutes[A] != null) ? Math.max(t.t1Minutes[A], (A ? t.oppMinutes : t.minutes) ?? 1) : ((A ? t.oppMinutes : t.minutes) ?? 1);
const FIRST = t.first === 'me' ? 0 : 1, MAXT = t.maxTurns ?? 10, MIN = { 0: t.minutes ?? 1, 1: t.oppMinutes ?? 1 };
const game = { id: 'fg', seed: String(t.gseed ?? t.seed ?? 7), first: FIRST, lab: true,
  seats: { 0: { name: 'A', deck: { main: mine, extra: (t.extra || ME.extra).slice(), side: [] }, hand: mine.slice(0, 5) }, 1: { name: 'o', deck: { ...OPP, main: theirs, ...(t.oppExtra ? { extra: t.oppExtra.slice() } : {}) }, hand: theirs.slice(0, 5) } },
  responses: [], cursor: { 0: 0, 1: 0 }, goldfish: [], bot: {}, script: { 0: ['any'], 1: ['any'] }, stopAfterTurn: null, ...(RULES ? { rules: RULES } : {}), ...(OPPB ? { preset: { 1: OPPB } } : {}) };
// your hand traps hit their key cards when a bottleneck file exists for their deck (same as the going-second test)
const chokeFile = `data/choke-${(t.opp || 'decks/o_ss_panama.ydk').replace(/^.*\//, '').replace(/\.ydk$/, '')}.json`;
if (OPPCHOKE) { game.choke = { ...(game.choke || {}), 1: OPPCHOKE }; }
if (fs.existsSync(chokeFile)) { const values = JSON.parse(fs.readFileSync(chokeFile, 'utf8')); const sorted = Object.values(values).sort((p, q) => q - p);
  game.choke = { ...(game.choke || {}), 0: { values, must: ['Sky Striker Mobilize - Engage!', 'Sky Striker Ace - Kagari', 'Branded Fusion', 'Aluber the Jester of Despia', 'Fallen of Albaz'], thr: Math.max(0.5, sorted[Math.min(3, sorted.length - 1)] ?? 0.5), top: Math.max(1, sorted[Math.min(1, sorted.length - 1)] ?? 1) } }; }
const clone = (x) => JSON.parse(JSON.stringify(x, (k, v) => typeof v === 'bigint' ? { $big: v.toString() } : v), (k, v) => (v && typeof v === 'object' && typeof v.$big === 'string') ? BigInt(v.$big) : v); // some answers (e.g. Elfnote's announces) are BigInt (fixed Nov 26)
const lpOf = (S2, seat) => S2.lp ? S2.lp[E.teamOf(S2.game, seat)] : 8000;

// Dec 1 (Belal: make the lab more reliable): smart battle — attack only where it pays. Before, every monster attacked and took the first
// target, so players lost LP attacking into bigger monsters. Now: strongest attacker first; attack if the opponent has no monsters, or if
// there is a target it beats (ATK-position: our ATK > theirs; DEF-position: our ATK > DEF; face-down: our ATK >= 2000); the target is the
// biggest one it beats (ATK-position first, for damage). Applies to both players. t.dumbBattle restores the old behaviour.
const SMART = !t.dumbBattle; let lastAtk = null;
const mons = (S2, team) => { try { return (S2.lb.duelQueryLocation(S2.h, { flags: E.QFLAGS, controller: team, location: E.L.MZONE }) || []).map((c, seq) => c && c.code ? { seq, atk: c.attack, def: c.defense, up: !!(c.position & 0x5), atkPos: !!(c.position & 0x3) } : null); } catch { return []; } };
const beats = (a, m) => !m.up ? a >= 2000 : m.atkPos ? a > m.atk : a > m.def;
function pickAttack(S2, seat, d) {
  const me = E.teamOf(S2.game, seat), op = 1 - me, my = mons(S2, me), th = mons(S2, op).filter(Boolean);
  const atks = (S2.pending.attacks || []).map((c, i) => ({ i, atk: (my[c.sequence] || {}).atk ?? 0, direct: !!c.can_direct })).sort((x, y) => y.atk - x.atk);
  for (const a of atks) { if (!th.length || a.direct || th.some(m => beats(a.atk, m))) { const j = (S2.pending.chains || []).length + a.i; if (/^Attack with/.test((d.options[j] || {}).label || '')) { lastAtk = a; return j; } } }
  return -1; }
function pickTarget(S2, seat, d) {
  const m = S2.pending; if (!m || !m.selects || !m.selects.length) return false; const me = E.teamOf(S2.game, seat);
  if (!m.selects.every(c => c.location === E.L.MZONE && c.controller !== me)) return false;
  const th = mons(S2, 1 - me); const a = lastAtk.atk;
  const cand = m.selects.map((c, i) => ({ i, mm: th[c.sequence] })).filter(x => x.mm);
  const good = cand.filter(x => beats(a, x.mm)).sort((x, y) => (y.mm.atkPos - x.mm.atkPos) || ((y.mm.atk || 0) - (x.mm.atk || 0)));
  const pick = good[0] || cand.sort((x, y) => (x.mm.atkPos ? x.mm.atk : x.mm.def) - (y.mm.atkPos ? y.mm.atk : y.mm.def))[0]; if (!pick) return false;
  const opt = d.options.find(o => o.idx === pick.i); if (!opt) return false;
  const a2 = E.answer(S2, seat, String(d.options.indexOf(opt) + 1)); if (!a2 || !a2.resps) return false;
  for (const x of a2.resps) if (!E.push(S2, { seat, resp: x.resp, label: x.label })) return false; return true; }

// Dec 1 (Belal: opponent too passive after breaking a board): turn 2+ plans value damage properly — sum ATK of face-up ATTACK-position
// monsters (engine query), a lethal bonus (+8) when that ATK covers the defender's LP and the defender has nothing left, and zero damage
// credit when the plan activated a card that stops its own attacks this turn (e.g. Prohibited Power Patron Portal - Terminus). t.oldEval = before.
let NOATK = null; const noAtkNames = () => { if (!NOATK) { NOATK = new Set(); try { for (const [, v] of cardDB().text) if (v && /you cannot (declare (an )?attacks?|attack)/i.test(v.desc || '')) NOATK.add(v.name); } catch {} } return NOATK; };
const noAtkThisTurn = (S2, from) => { const N = noAtkNames(); const rs = (S2.game && S2.game.responses) || []; for (let i = from; i < rs.length; i++) { const m = /^Activate (.+?) \(/.exec(rs[i].label || ''); if (m && N.has(m[1])) return true; } return false; };
const atkPot = (S2, seat) => { let s = 0; for (const m of mons(S2, E.teamOf(S2.game, seat))) if (m && m.up && m.atkPos) s += m.atk || 0; return s; };

// Dec 2 (Belal: a tester that learns): full board snapshot for training data — every card in hand, field, GY, banishment, Extra Deck
// and Xyz materials for both players, plus LP, deck counts, turn and whose turn. Saved in GAME.states when t.states (default on).
const snap = (S2, tag) => { try { const out = { tag, turn: S2.turn, lp: [lpOf(S2, 0), lpOf(S2, 1)], p: [] };
  for (const seat of [0, 1]) { const team = E.teamOf(S2.game, seat); const lb2 = S2.lb, h2 = S2.h;
    const q = (loc) => (lb2.duelQueryLocation(h2, { flags: E.QFLAGS, controller: team, location: loc }) || []);
    const cz = (arr) => arr.map((c, i) => c && c.code ? [c.code, i, c.position | 0, c.attack ?? null, c.defense ?? null, (c.overlay_cards || c.xyz_materials || []).length || 0] : null).filter(Boolean);
    out.p.push({ hand: q(E.L.HAND).filter(c => c && c.code).map(c => c.code), deck: lb2.duelQueryCount(h2, team, E.L.DECK), m: cz(q(E.L.MZONE)), s: cz(q(E.L.SZONE)),
      gy: q(E.L.GRAVE).filter(c => c && c.code).map(c => c.code), ban: q(E.L.REMOVED).filter(c => c && c.code).map(c => c.code), ex: q(E.L.EXTRA).filter(c => c && c.code).map(c => [c.code, c.position | 0]) }); }
  return out; } catch (e) { return { tag, err: String(e).slice(0, 80) }; } };
const STATES = t.states === false ? null : [];
const atkOf = (S2, seat) => { let s = 0; try { for (const c of (S2.field && S2.field[E.teamOf(S2.game, seat)] && S2.field[E.teamOf(S2.game, seat)].monsters) || []) if (c && c.faceup && c.attack) s += c.atk || 0; } catch {} return s; };
const sim = async (g) => { E.resetLib(); return autoAdvance(await E.simulate(clone(g))); };
const over = (S2) => S2.ended || lpOf(S2, 0) <= 0 || lpOf(S2, 1) <= 0;
// whose decision is pending, and the turn player's seat
const pseat = (S2) => S2.pending ? E.seatOf(S2.game, S2.pending.player) : -1;
const turnSeat = (S2) => ((S2.turn - 1) % 2 === 0) ? FIRST : 1 - FIRST;
// answer a prompt of `seat` outside the search: pass / decline / first legal choice
function passOne(S2, seat, prefer) { const d = E.decision(S2, seat); if (!d || !d.options.length) return false; let j = prefer ? d.options.findIndex(o => prefer.test(o.label)) : -1;
  if (j < 0) j = d.options.findIndex(o => /^(Pass|No|Cancel)\b/.test(o.label)); if (j < 0) j = 0;
  if (d.kind === 'multi' || d.kind === 'sum' || d.kind === 'unselect') { const txt = Array.from({ length: Math.max(1, d.min || 1) }, (_, k) => k + 1).join(' '); const a = E.answer(S2, seat, txt); if (!a || !a.resps) return false; for (const x of a.resps) if (!E.push(S2, { seat, resp: x.resp, label: x.label })) return false; return true; }
  const o = d.options[j]; if (o.resp === undefined || d.kind === 'place') { const a = E.answer(S2, seat, String(j + 1)); if (!a || !a.resps) return false; for (const x of a.resps) if (!E.push(S2, { seat, resp: x.resp, label: x.label })) return false; return true; } /* Dec 1: zone prompts (place) stalled the turn */
  return !!(o.resp && E.push(S2, { seat, resp: o.resp, label: o.label })); }
const log = []; let S = await sim(game);
for (let guard = 0; guard < 60 && !over(S) && S.turn <= MAXT; guard++) {
  const A = turnSeat(S), B = 1 - A, T = S.turn; S.game.goldfish = [B]; S.game.script = { [B]: ['any'] }; S.game.gfTurn = T;
  // 1) walk to A's Main Phase (draw / standby prompts: A passes, B defends by policy)
  for (let i = 0; i < 300 && S.pending && !over(S); i++) { autoAdvance(S); if (!S.pending || over(S)) break; if (S.pending.type === E.M.SELECT_IDLECMD && pseat(S) === A) break; if (pseat(S) !== A) break; if (!passOne(S, A)) break; }
  if (over(S)) break;
  if (!(S.pending && S.pending.type === E.M.SELECT_IDLECMD && pseat(S) === A && S.turn === T)) { log.push(`T${T}: no main phase reached`); break; }
  if (STATES) STATES.push(snap(S, 'start'));
  const pre = S.game.responses.map(e => ({ ...e })); const g0 = clone(S.game); g0.responses = pre; g0.goldfish = [B]; g0.script = { [B]: ['any'] }; g0.gfTurn = T;
  const bBefore = dsc(S, B), lpB0 = lpOf(S, B);
  const LEARN = (t.learned || []).includes(A); const VM = LEARN ? loadValue(((t.valueModels || {})[A]) || t.valueModel || 'data/value-v0.json') : null;
  const evalLearned = (S2) => { const th = dsc(S2, B), mi = dsc(S2, A); const lpA = lpOf(S2, A), lpB = lpOf(S2, B); if (lpB <= 0) return 50;
    const st = snap(S2, 'end'); if (st.err) return 0.8 * mi - 1.2 * th; return predictRaw(features(st, A, A, true, (mi - th) + (lpA - lpB) / 2000, oppKey, VM), VM); };
  const evalFn = LEARN ? evalLearned : t.oldEval ? (S2) => { const th = dsc(S2, B), mi = dsc(S2, A); const lpB = lpOf(S2, B); return 0.8 * mi - 1.2 * th + (th < 1 ? Math.min(atkOf(S2, A), Math.max(0, lpB)) / 1500 : 0) + (lpB <= 0 ? 20 : 0); }
    : (S2) => { const th = dsc(S2, B), mi = dsc(S2, A); const lpB = lpOf(S2, B); let dm = 0;
      if (T > 1 && th < 1) { const pot = noAtkThisTurn(S2, pre.length) ? 0 : atkPot(S2, A); dm = Math.min(pot, Math.max(0, lpB)) / 1500 + (pot >= lpB && lpB > 0 ? 8 : 0); }
      return 0.8 * mi - 1.2 * th + dm + (lpB <= 0 ? 20 : 0); };
  const search = (gg, mins) => searchT1(clone(gg), { seat: A, turn: T, ms: mins * 60000, nrpa: 3, seed: (t.sseed || 1) + T, evalFn });
  // 2) plan without seeing B's hand, play the plan until one of B's hand cards goes off, then re-plan
  // Nov 25: going first with a guide line (t.t1steps): turn 1 plays the guide's steps as written (labels matched like play.mjs) until one no longer
  // fits (a hand trap hit it, or a face-down banish took a piece), then the search finishes the turn from there
  let gq = g0, scripted = false;
  // Nov 28 (bridge): designed regex lines (replay.mjs syntax: regex per step, "?" optional, "A||B" priority, "@Card=zones"), picked by the hand
  let rxSteps = null; if (T === 1 && A === 0 && Array.isArray(t.t1lines)) { const hn = mine.slice(0, 5).map(c => name(c)); for (const L of t.t1lines) { if ((L.need || []).every(n => hn.includes(n)) && !(L.skip || []).some(n => hn.includes(n))) { rxSteps = L.steps; log.push('T1 designed line: ' + (L.id || '?')); break; } } }
  if (rxSteps) { try { const S0 = await sim(g0); let k = 0;
    const raw = rxSteps; const Z = {}; for (const l of raw.filter(l => l.startsWith('@'))) { const [n, z] = l.slice(1).split('='); Z[n] = z.split(','); }
    const steps = raw.filter(l => !l.startsWith('@'));
    const take = (d, jj) => { const o = d.options[jj]; if (o.resp === undefined) { const a = E.answer(S0, A, String(jj + 1)); if (!a || !a.resps) return false; for (const r of a.resps) if (!E.push(S0, { seat: A, resp: r.resp, label: r.label })) return false; return true; } return !!E.push(S0, { seat: A, resp: o.resp, label: o.label }); };
    for (let gd = 0; gd < 900 && S0.pending && !over(S0) && S0.turn === T; gd++) { autoAdvance(S0); if (!S0.pending || over(S0) || S0.turn !== T) break; if (pseat(S0) !== A) { if (process.env.DBGT1) { const dd = E.decision(S0, pseat(S0)); console.error("T1 other seat", pseat(S0), k, dd && dd.prompt, JSON.stringify((dd && dd.options || []).map(o => o.label)).slice(0, 300)); } break; }
      const d = E.decision(S0, A); if (!d || !d.options.length) break; const L = d.options.map(o => o.label); const pr = d.prompt || ''; let i = -1;
      const zm = pr.match(/^Zone for (.+?) —/); if (zm) { const key = Object.keys(Z).find(n => zm[1].includes(n)); if (key) for (const z of Z[key]) { i = L.findIndex(l => l === 'your ' + z); if (i >= 0) break; } }
      const idle = /^Main Phase: choose/.test(pr);
      while (i < 0 && k < steps.length) { const opt = steps[k].startsWith('?'); const alts = (opt ? steps[k].slice(1) : steps[k]).split('||').map(x => new RegExp(x)); let j = -1; for (const re of alts) { j = L.findIndex(l => re.test(l)); if (j >= 0) break; } if (j >= 0) { i = j; k++; break; } if (opt && idle) { k++; continue; } break; }
      if (i < 0 && idle) break;
      if (i < 0) { for (const p of [/^Pass/, /face-up Defense/, /^Yes$/, /^Finish selection/, /^your (EMZ-L|M\d|S\d)/]) { i = L.findIndex(l => p.test(l)); if (i >= 0) break; } }
      if (i < 0) break;
      if (!take(d, i)) break; }
    gq = clone(g0); gq.responses = S0.game.responses.map(e => ({ ...e })); scripted = true; log.push(`T1 designed line: ${k}/${steps.length} steps, then the search`); } catch (e) { log.push('T1 designed line failed: ' + String(e).slice(0, 100)); } }
  else if (T === 1 && Array.isArray(T1S(A)) && T1S(A).length) { try { const S0 = await sim(g0); let k = 0;
    for (let gd = 0; gd < 900 && S0.pending && !over(S0) && S0.turn === T && k < T1S(A).length; gd++) { autoAdvance(S0); if (!S0.pending || over(S0)) break; if (pseat(S0) !== A) { if (process.env.DBGT1) { const dd = E.decision(S0, pseat(S0)); console.error("T1 other seat", pseat(S0), k, dd && dd.prompt, JSON.stringify((dd && dd.options || []).map(o => o.label)).slice(0, 300)); } break; }
      const d = E.decision(S0, A); if (d && d.kind === 'announce') { const raw = String(T1S(A)[k] || ''); const nm = raw.replace(/^Declared\s+/i, ''); const a = /^Declared /i.test(raw) ? E.answer(S0, A, nm) : null; if (!a || !a.resps) break; let okA = true; for (const r of a.resps) if (!E.push(S0, { seat: A, resp: r.resp, label: r.label })) { okA = false; break; } if (!okA) break; k++; continue; } if (!d || !d.options.length) break; const st = String(T1S(A)[k]).trim().toLowerCase(); let j = d.options.findIndex(o => o.label.toLowerCase() === st); if (j < 0) j = d.options.findIndex(o => o.label.toLowerCase().includes(st)); // exact label first (Nov 30: 'Black Chaos' also matched 'Magician of Dark Chaos - Black Chaos')
      if (process.env.DBGT1 === '2') console.error('STEP', k, JSON.stringify(st).slice(0, 60), '| prompt', d.prompt, '|', d.options.slice(0, 4).map(o => o.label.slice(0, 50)).join(' || '));
      const take = (jj) => { const o = d.options[jj]; if (o.resp === undefined) { const a = E.answer(S0, A, String(jj + 1)); if (!a || !a.resps) return false; for (const r of a.resps) E.push(S0, { seat: A, resp: r.resp, label: r.label }); return true; } return !!E.push(S0, { seat: A, resp: o.resp, label: o.label }); };
      if (j >= 0) { if (!take(j)) break; k++; continue; }
      // a recorded window / yes-no / zone / position step that this game didn't ask for: skip it; also skip one step when the next one fits
      if (/^(pass\b|yes$|no$|your [ms]\d|face-(up|down)|default order|finish selection)/i.test(st)) { k++; continue; }
      if (k + 1 < T1S(A).length) { const s2 = String(T1S(A)[k + 1]).trim().toLowerCase(); if (d.options.some(o => o.label.toLowerCase().includes(s2))) { k++; continue; } }
      if (/battle position|^Zone for/i.test(d.prompt || '') || d.options.every(o => /^your [MS]\d|^face-up|^face-down/i.test(o.label))) { if (!take(0)) break; continue; }
      const pz = d.options.findIndex(o => /^Pass\b/i.test(o.label)); if (pz >= 0) { if (!take(pz)) break; continue; }
      if (process.env.DBGT1) { const dd = E.decision(S0, A); console.error('T1 stop at', k, JSON.stringify(T1S(A)[k]), dd && dd.prompt, JSON.stringify((dd && dd.options || []).map(o => o.label)).slice(0, 800)); } break; }
    gq = clone(g0); gq.responses = S0.game.responses.map(e => ({ ...e })); scripted = true; log.push(`T1 ${A === 0 ? 'guide' : 'opponent'} line: ${k}/${T1S(A).length} steps as written, then the search`); } catch (e) { log.push('T1 guide line failed: ' + String(e).slice(0, 100)); } }
  const skipOpp = !!(t.oppSkipT1 && T === 1 && A === 1); // Dec 1: opponent's turn 1 is the preset end board — no search, straight to End Phase
  let plan = null; if (!scripted && !skipOpp) try { const gp = clone(g0); gp.noHand = { [B]: true }; const rp = await search(gp, mins(A, T) * 0.4); plan = (rp.raw || []).slice(pre.length).filter(e => e.seat === A && !e.auto); } catch {}

  if (plan && plan.length) { const S0 = await sim(g0); let k = 0; const hit = () => S0.game.responses.slice(pre.length).some(e => e.seat === B && /^Activate .*\(hand\)/.test(e.label || ''));
    for (let i = 0; i < 5000 && S0.pending && !over(S0) && S0.turn === T && k < plan.length && !hit(); i++) { autoAdvance(S0); if (!S0.pending || over(S0) || hit()) break; if (pseat(S0) !== A) { if (process.env.DBGT1) { const dd = E.decision(S0, pseat(S0)); console.error("T1 other seat", pseat(S0), k, dd && dd.prompt, JSON.stringify((dd && dd.options || []).map(o => o.label)).slice(0, 300)); } break; } const e = plan[k]; let ok = false;
      try { if (e.label) { const d = E.decision(S0, A); const o = d && d.options.find(x => x.label === e.label); if (o && o.resp) ok = E.push(S0, { seat: A, resp: o.resp, label: o.label }); else ok = E.push(S0, { seat: A, resp: e.resp, label: e.label }); } else ok = E.push(S0, { seat: A, resp: e.resp }); } catch { ok = false; }
      if (!ok) break; k++; }
    gq = clone(g0); gq.responses = S0.game.responses.map(e => ({ ...e })); }
  // Dec 1 (t.fair): no peeking. Plan with the other player's hand AND face-down cards hidden, play the plan until one of those hidden cards goes off,
  // then re-plan from there (again hidden), up to 4 rounds. Before this the final search saw their hand and set cards and played around them.
  let r; if (skipOpp) r = { raw: gq.responses };
  else if (t.fair && !scripted) { let gcur = clone(g0); gcur.responses = pre.map(e => ({ ...e })); const tot = mins(A, T);
    for (let round = 0; round < 4; round++) { const gp = clone(gcur); gp.noHand = { [B]: true }; gp.noSet = { [B]: true }; let rp; try { rp = await search(gp, tot / 4); } catch { break; }
      const base = gcur.responses.length; const pl = (rp.raw || []).slice(base).filter(e => e.seat === A && !e.auto); if (!pl.length) break;
      const S0 = await sim(gcur); let k = 0; const hid = () => S0.game.responses.slice(base).some(e => e.seat === B && /^Activate .*\((hand|S\d)\)/.test(e.label || ''));
      for (let i = 0; i < 5000 && S0.pending && !over(S0) && S0.turn === T && k < pl.length && !hid(); i++) { autoAdvance(S0); if (!S0.pending || over(S0) || hid()) break; if (pseat(S0) !== A) { if (process.env.DBGT1) { const dd = E.decision(S0, pseat(S0)); console.error("T1 other seat", pseat(S0), k, dd && dd.prompt, JSON.stringify((dd && dd.options || []).map(o => o.label)).slice(0, 300)); } break; } const e = pl[k]; let ok = false;
        try { const d = E.decision(S0, A); const o2 = e.label && d && d.options.find(x => x.label === e.label); ok = o2 && o2.resp !== undefined ? E.push(S0, { seat: A, resp: o2.resp, label: o2.label }) : E.push(S0, { seat: A, resp: e.resp, label: e.label }); } catch { ok = false; }
        if (!ok) break; k++; }
      gcur = clone(g0); gcur.responses = S0.game.responses.map(e => ({ ...e })); if (!hid()) break; }
    r = { raw: gcur.responses }; }
  else try { r = await search(gq, mins(A, T)); } catch { r = { raw: gq.responses }; }
  const g1 = clone(g0); g1.responses = (r.raw || gq.responses).map(e => ({ ...e })); S = await sim(g1); S.game.goldfish = [B]; S.game.script = { [B]: ['any'] }; S.game.gfTurn = T;
  const bMain = dsc(S, B), aMain = dsc(S, A);
  // 3) battle (not on the first turn of the game): every monster that can attack does; then end the turn
  let attacks = 0, bpDone = false; lastAtk = null;
  for (let i = 0; i < 400 && S.pending && !over(S) && S.turn === T; i++) { autoAdvance(S); if (!S.pending || over(S) || S.turn !== T) break; if (pseat(S) !== A) break;
    const ty = S.pending.type; const d = E.decision(S, A); if (!d || !d.options.length) break; let j = -1;
    if (ty === E.M.SELECT_IDLECMD) { j = T > 1 && !attacks && !bpDone ? d.options.findIndex(o => o.label === 'Go to Battle Phase') : -1; if (j >= 0) bpDone = true; if (j < 0) j = d.options.findIndex(o => /^Go to End Phase/.test(o.label)); }
    else if (ty === E.M.SELECT_BATTLECMD) { j = SMART ? pickAttack(S, A, d) : d.options.findIndex(o => /^Attack with/.test(o.label)); if (j >= 0) attacks++; if (j < 0) j = d.options.findIndex(o => /End Phase/.test(o.label)); if (j < 0) j = d.options.findIndex(o => /Main Phase 2/.test(o.label)); }
    else if (SMART && lastAtk && (ty === E.M.SELECT_CARD) && pickTarget(S, A, d)) { lastAtk = null; continue; }
    else { if (!passOne(S, A)) break; continue; }
    if (j < 0) break; const o = d.options[j];
    if (!o.resp || !E.push(S, { seat: A, resp: o.resp, label: o.label })) break; }
  // finish the End Phase (discard to hand size, end-phase effects): A answers with the first legal choice
  for (let i = 0; i < 200 && S.pending && !over(S) && S.turn === T; i++) { autoAdvance(S); if (!S.pending || over(S) || S.turn !== T) break; const ps = pseat(S); if (!passOne(S, ps, ps === A ? /End Phase/ : null)) break; }
  const who = A === 0 ? 'you' : 'opp';
  if (STATES) STATES.push(snap(S, 'end'));
  log.push(`T${T} ${who}: board ${aMain.toFixed(1)} vs ${bMain.toFixed(1)} (theirs was ${bBefore.toFixed(1)}), attacks ${attacks}, LP you ${lpOf(S, 0)} / opp ${lpOf(S, 1)}`);
  if (S.turn === T && !over(S)) { log.push(`T${T}: turn did not end`); break; }
}
const lp = [lpOf(S, 0), lpOf(S, 1)]; let winner = null, how = 'turn limit';
const stalled = log.some(l => /turn did not end|no main phase reached/.test(l));
if (lp[1] <= 0) { winner = 'me'; how = 'LP'; } else if (lp[0] <= 0) { winner = 'opp'; how = 'LP'; }
else if (S.ended) { winner = S.winner === E.teamOf(S.game, 0) ? 'me' : S.winner === E.teamOf(S.game, 1) ? 'opp' : null; how = 'game ended'; }
else { const d0 = dsc(S, 0), d1 = dsc(S, 1); const edge = (lp[0] - lp[1]) / 2000 + (d0 - d1); if (Math.abs(edge) >= 1.5) { winner = edge > 0 ? 'me' : 'opp'; how = `ahead at turn limit (${edge.toFixed(1)})`; } }
const oppActs = S.game.responses.filter(e => e.seat === 1 && /^Activate /.test(e.label || '')).map(e => (/^Activate (.+?) \(/.exec(e.label) || [])[1] || e.label.slice(9, 40));
if (stalled) { winner = null; how = 'stalled'; }
const out = { winner, turns: S.turn, lp, how, oppActs, stalled, first: FIRST === 0 ? 'me' : 'opp', hand: mine.slice(0, FIRST === 0 ? 5 : 6).map(c => name(c)), log, ...(STATES ? { states: STATES } : {}) };
console.log('GAME ' + JSON.stringify(out));
