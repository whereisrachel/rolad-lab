// Measured board score (Belal, Nov 30): each card's value is how often it actually activated against real meta-deck turns
// (cardprobe.mjs -> data/cardvalue-measured.json), not an invented weight. Each card name counts once.
// measured(S, seat) = sum over the seat's field (face-up or set) of its field/set value + sum over its hand of its hand value.
import fs from 'fs'; import path from 'path'; import { fileURLToPath } from 'url';
import { teamOf, L } from './engine.mjs';
const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
let TAB = null;
function table() { if (TAB) return TAB; const f = path.join(ROOT, 'data', 'cardvalue-measured.json'); TAB = fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : {}; return TAB; }
export function measuredReady() { return Object.keys(table()).length > 0; }
export function measured(S, seat, detail = false) {
  const T = table(); const { lb, h } = S; const me = teamOf(S.game, seat);
  const q = (loc) => lb.duelQueryLocation(h, { flags: 0x1 | 0x2 | 0x200, controller: me, location: loc }).filter(c => c && c.code);
  const seen = new Set(); let v = 0; const parts = [];
  for (const c of [...q(L.MZONE), ...q(L.SZONE)]) { const e = T[String(c.code)]; if (!e || seen.has('f' + e.name)) continue; seen.add('f' + e.name);
    const w = Math.max(e.field ?? 0, e.set ?? 0); if (w > 0) { v += w; parts.push(`${e.name} ${w.toFixed(2)}`); } }
  for (const c of q(L.HAND)) { const e = T[String(c.code)]; if (!e || seen.has('h' + e.name)) continue; seen.add('h' + e.name);
    const w = e.hand ?? 0; if (w > 0) { v += w; parts.push(`hand ${e.name} ${w.toFixed(2)}`); } }
  return detail ? { v, parts } : v;
}
