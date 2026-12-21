# Strong-opponent test (Dec 8), one opponent list per GitHub machine: the newest model plays paired deals against that list,
# ROLAD going first and going second; in the 'strong' game of each pair the opponent searches every decision of the first two
# turns (port/strong_eval.py). Posts ROLAD's win % in normal vs strong games to the hub log.
import os, sys, json, argparse, subprocess, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubc

p = argparse.ArgumentParser()
p.add_argument('--rt', required=True); p.add_argument('--opp', required=True); p.add_argument('--who', default='gh-strong')
p.add_argument('--games', type=int, default=20, help='paired deals per process (4 processes: 2 going first, 2 going second)')
p.add_argument('--rolad-file', default='', help='play ROLAD with this model file instead of the newest hub model')
p.add_argument('--shard', type=int, default=0, help='Dec 19 (Belal: "Do both"): each opponent runs as 2 shards with different deals, doubling the games per test; shard 0 keeps the old deals')
p.add_argument('--think-every', type=int, default=4, help='Dec 21 (whole-game thinking): every Nth deal is also played with ROLAD thinking too (0 = off)')
p.add_argument('--opp-model', default='', help='Dec 10: a FIXED model file for the opponent side (moves, search, judging)')
a = p.parse_args()
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PORT = os.path.join(HERE, 'port')
run = os.path.join(os.path.abspath(a.rt), 'run'); work = os.path.abspath('strong-work'); os.makedirs(work, exist_ok=True)
if a.rolad_file:
    mp = os.path.abspath(a.rolad_file); model = os.path.basename(mp)
    mm_ = re.search(r'([0-9.]+)M', model); step = float(mm_.group(1)) * 1e6 if mm_ else 0
else:
    model, step = hubc.newest('model-')
    if not model: sys.exit('no model on the hub')
    mp = os.path.join(work, model); hubc.get(model, mp)
n = max(2, os.cpu_count() or 2); procs = []
for k in range(n):
    seat = k % 2
    cmd = [sys.executable, os.path.join(PORT, 'strong_eval.py'), mp, '--opp', a.opp, '--rolad-seat', str(seat), '--games', str(a.games),
           '--run', run, '--think-every', str(a.think_every), '--seed', str(1000 + k * 7919 + int(step) % 997 + a.shard * 104729)] + (['--opp-model', os.path.abspath(a.opp_model)] if a.opp_model else [])
    procs.append((seat, subprocess.Popen(cmd, env=dict(os.environ, OMP_NUM_THREADS='1'), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)))
tot = {0: [0, 0, 0], 1: [0, 0, 0]}; srch = chg = 0; errs = []; bd = [0, 0, 0, 0]; th = {0: [0, 0, 0], 1: [0, 0, 0]}   # Mediclius board: games, wins; without: games, wins
for seat, pr in procs:
    txt = pr.communicate()[0]; mm = re.search(r'STRONG (\{.*\})', txt)
    if not mm: errs.append(txt[-300:]); continue
    j = json.loads(mm.group(1)); g = j['games']
    t = tot[seat]; t[0] += g; t[1] += round(j['normal'] * g); t[2] += round(j['strong'] * g); srch += j['searched']; chg += j['changed']
    for i, k in enumerate(('think_g', 'think_w', 'think_s')): th[seat][i] += j.get(k, 0)
    for i, k in enumerate(('medi_g', 'medi_w', 'nomedi_g', 'nomedi_w')): bd[i] += j.get(k, 0)
parts = []
for seat, name in ((0, '1st'), (1, '2nd')):
    g, nw, sw = tot[seat]
    if g: parts.append(f'{name}: normal {100 * nw / g:.0f}% vs strong {100 * sw / g:.0f}% ({g} deals)')
vs = f'{a.opp} (fixed opponent model {os.path.basename(a.opp_model)})' if a.opp_model else a.opp
msg = (f'strong-opponent test {model} ({step / 1e6:.1f}M) vs {vs}: ' + ' | '.join(parts) +
       f' | opponent searched {srch} decisions, changed {chg}' +
       ''.join(f' | ROLAD thinking too, {nm}: {100 * th[s_][1] / th[s_][0]:.0f}% vs strong {100 * th[s_][2] / th[s_][0]:.0f}% on the same {th[s_][0]} deals' for s_, nm in ((0, '1st'), (1, '2nd')) if th[s_][0]) +
       (f' | ROLAD 1st vs strong, turn-1 board with Mediclius: won {bd[1]}/{bd[0]}, without: won {bd[3]}/{bd[2]}' if bd[0] + bd[2] else '')) if parts else f'strong-opponent test vs {a.opp} failed: ' + ' / '.join(errs[:1])
print(msg); hubc.log(a.who, msg)
