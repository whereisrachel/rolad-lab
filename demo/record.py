# Phase 2: turn aligned lab lines (align.py output) into demonstration shards for the trainer.
# Each line is replayed in ygoenv with the current model running alongside, so every recorded decision carries the
# model's own memory at that point, exactly like the planner's shards: obs, mem (ROLAD's LSTM state), act.
# Only decisions taken from the lab line with more than one legal option are recorded.
import os, sys, json, glob, time, argparse
import numpy as np, torch
sys.path.insert(0, os.environ.get('YGOAI_PORT', '/tmp/port/ygoai_torch')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
q = argparse.ArgumentParser()
q.add_argument('--aligned', nargs='+', required=True)
q.add_argument('--model', required=True)
q.add_argument('--out', default='/tmp/demo/shards')
q.add_argument('--shard-rows', type=int, default=4000)
q.add_argument('--min-dec', type=int, default=8, help='skip lines that replayed fewer decisions than this')
q.add_argument('--prefix', default='demo')
b, rest = q.parse_known_args()
sys.argv = [sys.argv[0]] + rest
import align as A
from model import RNNAgent

torch.set_num_threads(int(os.environ.get('OMP_NUM_THREADS', '0')) or max(1, os.cpu_count() or 1))
m = RNNAgent(); ck = torch.load(b.model, map_location='cpu', weights_only=False); m.load_state_dict(ck['model'], strict=False); m.eval()
K = ('cards_', 'global_', 'actions_', 'h_actions_')
os.makedirs(b.out, exist_ok=True)
rows = []; n_lines = n_dec = n_bad = n_agree = 0; t0 = time.time()


def flush(final=False):
    global rows
    while rows and (len(rows) >= b.shard_rows or final):
        part, rows = rows[:b.shard_rows], rows[b.shard_rows:]
        arr = {k: np.stack([r[0][k] for r in part]) for k in K}
        name = os.path.join(b.out, f'{b.prefix}_{int(time.time() * 1000)}')
        np.savez_compressed(name + '.tmp', mem=np.stack([r[1] for r in part]).astype(np.float32), act=np.array([r[2] for r in part], np.int64), **arr)
        os.replace(name + '.tmp.npz', name + '.npz')
        print('wrote', os.path.basename(name) + '.npz', len(part), 'decisions', flush=True)


for path in b.aligned:
    for line in open(path):
        res = json.loads(line)
        if 'acts' not in res or res.get('n_dec', 0) < b.min_dec: continue
        o, inf = A.fresh(res['order'], res['seed'], (res.get('draws') or []) + [0] * 24)
        z = torch.zeros(1, m.rnn_c); r1, r2 = (z, z.clone()), (z.clone(), z.clone())
        got = []; ok = True
        for x, lab in zip(res['acts'], res['lab']):
            tp = int(inf['to_play'][0]); nl = max(1, int((o['actions_'][0][:, 3] != 0).sum()))
            if x >= nl: ok = False; break   # replay drifted (should not happen: the engine is deterministic)
            ob = {k: torch.from_numpy(o[k]) for k in K}
            with torch.no_grad():
                (n1, n2), lg, v, _ = m.step(ob, r1, r2, torch.tensor([tp == 0]), torch.zeros(1, dtype=torch.bool))
            if tp == 0 and lab >= 0 and nl > 1:
                got.append(({k: o[k][0].copy() for k in K}, torch.cat([r1[0], r1[1]], -1)[0].numpy(), int(x)))
                n_agree += int(int(lg[0, :nl].argmax()) == int(x))
            r1, r2 = n1, n2
            o, rw, te, tr, inf = A.ENV.step(np.array([x], np.int32))
            if te[0] or tr[0]: break
        if not ok: n_bad += 1; continue
        rows += got; n_lines += 1; n_dec += len(got); flush()
flush(final=True)
print(f'DONE lines {n_lines} decisions {n_dec} drifted {n_bad} | model already picks the lab move {n_agree / max(1, n_dec):.1%} | {time.time() - t0:.0f}s', flush=True)
