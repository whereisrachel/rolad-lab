// src/value.mjs (Dec 2) — learned judge: probability that a player wins from the current board.
// Trained offline (learn/train_value.py, learn/retrain.py) on full-game board snapshots; gradient-boosted trees over counts,
// LP, card-text vectors per zone, matchup (v1+) and the hand-written score. Feature order MUST match train_value.py.
// Several models can be loaded at once (self-play: candidate vs best); functions take the model, default = last loaded.
import fs from 'fs';
const CACHE = new Map(); let M = null;
export function loadValue(path = 'data/value-v0.json') { if (!CACHE.has(path)) CACHE.set(path, JSON.parse(fs.readFileSync(path, 'utf8'))); M = CACHE.get(path); return M; }
const Z = (n) => new Array(n).fill(0);
function zv(m, codes) { const v = Z(m.dim); for (const c of codes) { const r = m.cv[String(c)]; if (r) for (let i = 0; i < m.dim; i++) v[i] += r[i]; } return v; }
function sideDense(m, s) {
  const mz = s.m || [], sz = s.s || [];
  const atk = mz.filter(x => x[2] & 0x5).map(x => x[3] || 0);
  const up = sz.filter(x => x[2] & 0x5).length, down = sz.length - up;
  return [(s.hand || []).length, (s.deck || 0) / 40, mz.length, up, down, (s.gy || []).length / 10, (s.ban || []).length / 10,
    atk.reduce((a, b) => a + b, 0) / 10000, (atk.length ? Math.max(...atk) : 0) / 5000, mz.filter(x => x[2] & 0x3).length / 5,
    ...zv(m, mz.map(x => x[0])), ...zv(m, sz.map(x => x[0])), ...zv(m, s.hand || []), ...zv(m, s.gy || [])];
}
// st = snapshot (fullgame snap()), me = seat (0/1), turnPlayer = seat whose turn it is, tagEnd = end-of-turn flag,
// hand = hand-written score from me's view ((my board − their board) + (my LP − their LP) / 2000), or null; oppKey = e.g. 'o_toon'.
export function features(st, me, turnPlayer, tagEnd, hand, oppKey, m = M) {
  const a = st.p[me], b = st.p[1 - me], lp = st.lp;
  return [lp[me] / 8000, lp[1 - me] / 8000, (lp[me] - lp[1 - me]) / 8000, st.turn / 10, turnPlayer === me ? 1 : 0, tagEnd ? 1 : 0,
    ...sideDense(m, a), ...sideDense(m, b), ...(m.opps ? [...m.opps.map(o => o === oppKey ? 1 : 0), me === 0 ? 1 : 0] : []), hand == null ? 0 : hand, hand == null ? 1 : 0];
}
export function predictRaw(x, m = M) { let s = m.base;
  for (const t of m.trees) { let k = 0; for (;;) { const n = t[k]; if (n[4]) { s += n[5]; break; } const v = x[n[0]]; k = (v == null || Number.isNaN(v)) ? (n[6] ? n[2] : n[3]) : (v <= n[1] ? n[2] : n[3]); } }
  return s; }
export const prob = (x, m = M) => 1 / (1 + Math.exp(-predictRaw(x, m)));
