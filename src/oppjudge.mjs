// src/oppjudge.mjs (Dec 3) — results-based judge for an OPPONENT deck's turn-1 board.
// Score = the learned value model's chance (log-odds) that this deck beats ROLAD from the end of its turn 1, seen from the
// opponent's seat with ROLAD to move next. ROLAD's real hand is unknown, so three fixed 6-card sample hands from the ROLAD
// list stand in for it (same three every time, so boards are compared on equal terms). Used by deepw (search target for
// opponent line libraries) and oppkeep.mjs (re-scoring stored lines when the model changes). No hand-written card list is the
// target any more; the deck-rules board score is passed in only as the one input the model saw in training.
import fs from 'fs';
import { parseYdk } from './cards.mjs';
import { loadValue, features, predictRaw } from './value.mjs';

export function rolHands(vsDeck = 'decks/final-br.ydk') {
  const RD = parseYdk(fs.readFileSync(vsDeck, 'utf8'));
  const hands = [1, 2, 3].map(k => { const a = RD.main.slice(); let s = 9000 + k; const r = () => (s = (s * 1103515245 + 12345) % 2147483648) / 2147483648;
    for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a.slice(0, 6); });
  return { hands, deckLeft: RD.main.length - 6 };
}

// me = the opponent deck's side snapshot { hand, deck, m, s, gy, ban }; hw = its hand-written board score minus ROLAD's (~0.8 from hand traps)
export function scoreOpp(VM, me, hw, asOpp, R, turn = 1, lp = 8000) {
  let tot = 0;
  for (const h of R.hands) { const st = { tag: 'end', turn, lp: [8000, lp], p: [{ hand: h, deck: R.deckLeft, m: [], s: [], gy: [], ban: [], ex: [] }, me] };
    tot += predictRaw(features(st, 1, 1, true, hw, asOpp, VM), VM); }
  return 5 + 2.5 * tot / R.hands.length; // scaled to sit near the old 0-12 board range; monotonic in the win chance
}

export function sideOf(E, S, seat) {
  const team = E.teamOf(S.game, seat); const q = (loc) => (S.lb.duelQueryLocation(S.h, { flags: E.QFLAGS, controller: team, location: loc }) || []);
  const cz = (arr) => arr.map((c, i) => c && c.code ? [c.code, i, c.position | 0, c.attack ?? null, c.defense ?? null, (c.overlay_cards || c.xyz_materials || []).length || 0] : null).filter(Boolean);
  return { hand: q(E.L.HAND).filter(c => c && c.code).map(c => c.code), deck: S.lb.duelQueryCount(S.h, team, E.L.DECK), m: cz(q(E.L.MZONE)), s: cz(q(E.L.SZONE)),
    gy: q(E.L.GRAVE).filter(c => c && c.code).map(c => c.code), ban: q(E.L.REMOVED).filter(c => c && c.code).map(c => c.code), ex: [] };
}

export { loadValue };
