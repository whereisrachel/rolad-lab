// The only inputs are counts of gains and losses from ten replayed strata.
// Resample paired differences within each opponent and seat, never across models.
import { createHash } from 'node:crypto';

const input = JSON.parse(process.argv[2]);
const { rows, seed } = input;
if (!Number.isInteger(seed) || seed <= 0 || seed > 0xffffffff ||
    !Array.isArray(rows) || rows.length !== 10 ||
    !rows.every(r => Array.isArray(r) && r.length === 2 &&
      r.every(n => Number.isInteger(n) && n >= 0) && r[0] + r[1] <= 64))
  throw Error('Invalid matched counts');

const reps = 25000;
const hist = [320, 320, 128, 640].map(n => new Uint32Array(n * 2 + 1));
let state = seed;
for (let j = 0; j < reps; ++j) {
  let first = 0, second = 0, hard = 0;
  for (let k = 0; k < 10; ++k) {
    const [gain, loss] = rows[k];
    let net = 0;
    for (let i = 0; i < 64; ++i) {
      // Mulberry32. Use the high six bits for the 64 equally likely deals.
      let t = state = (state + 0x6D2B79F5) | 0;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      const idx = (t ^ (t >>> 14)) >>> 26;
      net += idx < gain ? 1 : idx < gain + loss ? -1 : 0;
    }
    if (k % 2 === 0) first += net;
    else {
      second += net;
      if (k < 4) hard += net;
    }
  }
  ++hist[0][first + 320];
  ++hist[1][second + 320];
  ++hist[2][hard + 128];
  ++hist[3][first + second + 640];
}
const key = createHash('sha256').update(JSON.stringify([seed, rows])).digest('hex');
const bins = hist.map(h => Array.from(h.entries()).filter(([, count]) => count > 0));
console.log(JSON.stringify({ key, reps, bins }));
