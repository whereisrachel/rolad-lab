// src/value.mjs (Dec 2) — learned judge v0: probability that a player wins from the current board.
// Trained offline (learn/train_value.py) on full-game board snapshots; gradient-boosted trees over counts, LP, card-text
// vectors per zone and the hand-written score. Model file: data/value-v0.json. Feature order MUST match train_value.py.
import fs from 'fs';
let M = null;
export function loadValue(path = 'data/value-v0.json') { if (!M) M = JSON.parse(fs.readFileSync(path, 'utf8')); return M; }
const Z = (n) => new Array(n).fill(0);
function zv(codes) { const v = Z(M.dim); for (const c of codes) { const r = M.cv[String(c)]; if (r) for (let i = 0; i < M.dim; i++) v[i] += r[i]; } return v; }
function sideDense(s) {
  const m = s.m || [], sz = s.s || [];
  const atk = m.filter(x => x[2] & 0x5).map(x => x[3] || 0);
  const up = sz.filter(x => x[2] & 0x5).length, down = sz.length - up;
  return [(s.hand || []).length, (s.deck || 0) / 40, m.length, up, down, (s.gy || []).length / 10, (s.ban || []).length / 10,
    atk.reduce((a, b) => a + b, 0) / 10000, (atk.length ? Math.max(...atk) : 0) / 5000, m.filter(x => x[2] & 0x3).length / 5,
    ...zv(m.map(x => x[0])), ...zv(sz.map(x => x[0])), ...zv(s.hand || []), ...zv(s.gy || [])];
}
// st = snapshot (fullgame snap()), me = seat (0/1), turnPlayer = seat whose turn it is, tagEnd = end-of-turn flag,
// hand = hand-written score from me's view ((my board − their board) + (my LP − their LP) / 2000), or null.
export function features(st, me, turnPlayer, tagEnd, hand, oppKey) {
  const a = st.p[me], b = st.p[1 - me], lp = st.lp;
  return [lp[me] / 8000, lp[1 - me] / 8000, (lp[me] - lp[1 - me]) / 8000, st.turn / 10, turnPlayer === me ? 1 : 0, tagEnd ? 1 : 0,
    ...sideDense(a), ...sideDense(b), ...(M.opps ? [...M.opps.map(o => o === oppKey ? 1 : 0), me === 0 ? 1 : 0] : []), hand == null ? 0 : hand, hand == null ? 1 : 0];
}
export function predictRaw(x) { let s = M.base;
  for (const t of M.trees) { let k = 0; for (;;) { const n = t[k]; if (n[4]) { s += n[5]; break; } const v = x[n[0]]; k = (v == null || Number.isNaN(v)) ? (n[6] ? n[2] : n[3]) : (v <= n[1] ? n[2] : n[3]); } }
  return s; }
export const prob = (x) => 1 / (1 + Math.exp(-predictRaw(x)));
