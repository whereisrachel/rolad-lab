# Head-to-head: model A vs model B playing full games of ROLAD vs an opponent deck, both sides AI, seats swapped every game.
# Reports ROLAD's win rate when A pilots ROLAD vs when B pilots ROLAD (same matchup, same seat), and A's overall score.
# python h2h.py A.flax_model B.flax_model --opp o_toon --rolad-seat 0|1 --games 120 --envs 16 --run /tmp/ygow --device cpu
import argparse, os, sys, time, json
import numpy as np
import torch
torch.backends.cudnn.enabled = False  # on AMD this is MIOpen, whose run-time kernel compiler is broken on Windows (gpu-check.log)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import RNNAgent
from convert import load_into

p = argparse.ArgumentParser()
p.add_argument('a'); p.add_argument('b')
p.add_argument('--opp', default='o_toon'); p.add_argument('--rolad', default='final-br'); p.add_argument('--rolad-seat', type=int, default=0)
p.add_argument('--games', type=int, default=120); p.add_argument('--envs', type=int, default=16); p.add_argument('--threads', type=int, default=4)
p.add_argument('--run', default='.'); p.add_argument('--code-list', default=None); p.add_argument('--device', default='cpu'); p.add_argument('--seed', type=int, default=1)
p.add_argument('--out', default=None)
p.add_argument('--hide-ids-a', action='store_true'); p.add_argument('--hide-ids-b', action='store_true')  # zero card ids in cards_ (= the old engine)
a = p.parse_args()
dev = torch.device(a.device)
import ygoenv
from ygoai.utils import init_ygopro
os.chdir(a.run)
init_ygopro('YGOPro-v1', 'english', os.path.join(a.run, 'decks'), a.code_list or os.path.join(a.run, 'code_list_ours.txt'))
d1, d2 = (a.rolad, a.opp) if a.rolad_seat == 0 else (a.opp, a.rolad)
N = a.envs
envs = ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=N, num_threads=min(N, a.threads), seed=a.seed, deck1=d1, deck2=d2,
                   player=-1, max_options=128, n_history_actions=32, play_mode='self', async_reset=False, verbose=False, record=False)
def load(path):
    m = RNNAgent()
    if path.endswith('.pt'):
        ck = torch.load(path, map_location='cpu', weights_only=False)
        sd = ck['model'] if isinstance(ck, dict) and 'model' in ck else ck
        r = m.load_state_dict(sd, strict=False)
        pn = {n for n, _ in m.named_parameters()}
        miss = [k for k in r.missing_keys if k in pn]
        assert not miss and not r.unexpected_keys, (miss[:5], r.unexpected_keys[:5])
    else: load_into(m, path)
    return m.to(dev).eval()
A, B = load(a.a), load(a.b)
obs, info = envs.reset()
seatA = np.array([i % 2 for i in range(N)])  # which duel seat model A sits in, per env (flips every game)
rA = A.init_rnn_state(N, dev); rB = B.init_rnn_state(N, dev)
res = []; t0 = time.time(); steps = 0
with torch.inference_mode():
    while len(res) < a.games:
        to_play = info['to_play']; useA = torch.from_numpy(to_play == seatA).to(dev)
        o = {k: torch.from_numpy(obs[k]).to(dev) for k in ('cards_', 'global_', 'actions_', 'h_actions_')}  # no mask_: models are trained without it (cleanba skip_mask=True)
        outs = []
        oh = None
        if a.hide_ids_a or a.hide_ids_b:
            oh = dict(o); oh['cards_'] = o['cards_'].clone(); oh['cards_'][..., :2] = 0
        for m, r, hid in ((A, rA, a.hide_ids_a), (B, rB, a.hide_ids_b)):
            fa, fs, mask, _ = m.encoder(oh if hid else o)
            r2, h = m.lstm(r, fs)
            outs.append((r2, m.actor(h, fa, mask)))
        (rA2, lA), (rB2, lB) = outs
        rA = tuple(torch.where(useA[:, None], x, y) for x, y in zip(rA2, rA))
        rB = tuple(torch.where(useA[:, None], y, x) for x, y in zip(rB2, rB))
        act = torch.where(useA[:, None], lA, lB).argmax(-1).cpu().numpy().astype(np.int32)
        obs, r, term, trunc, info = envs.step(act); steps += 1
        done = term | trunc
        for i in np.nonzero(done)[0]:
            win_seat = int(to_play[i]) if r[i] > 0 else 1 - int(to_play[i])
            res.append({'a_seat': int(seatA[i]), 'win_seat': win_seat})
            seatA[i] = 1 - seatA[i]
        if done.any():
            dd = torch.from_numpy(done).to(dev)[:, None]
            rA = tuple(torch.where(dd, torch.zeros_like(x), x) for x in rA); rB = tuple(torch.where(dd, torch.zeros_like(x), x) for x in rB)
res = res[:a.games]
rs = a.rolad_seat
aR = [g['win_seat'] == rs for g in res if g['a_seat'] == rs]   # A pilots ROLAD
bR = [g['win_seat'] == rs for g in res if g['a_seat'] != rs]   # B pilots ROLAD
aw = np.mean([g['win_seat'] == g['a_seat'] for g in res])
out = {'opp': a.opp, 'rolad_first': rs == 0, 'games': len(res), 'rolad_win_A': float(np.mean(aR)), 'nA': len(aR),
       'rolad_win_B': float(np.mean(bR)), 'nB': len(bR), 'A_score': float(aw), 'secs': round(time.time() - t0), 'steps': steps}
print('H2H ' + json.dumps(out), flush=True)
if a.out:
    with open(a.out, 'a') as f: f.write(json.dumps(out) + '\n')
