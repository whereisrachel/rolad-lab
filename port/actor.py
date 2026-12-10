# Play side of train.py's play-and-learn overlap (Dec 9; Belal: speed training up). train.py starts this as its own process (its
# own Python, so playing and learning don't take turns on Python's lock). It runs the self-play games: while train.py learns from
# one batch, this plays the next batch with the weights train.py sent last (one update older; PPO's ratio accounts for that).
# Messages are pickled over stdin (from train.py) and stdout (to train.py); this process prints nothing else to stdout.
# The play loop is the same as train.py's own (single-process) rollout.
import os, sys, pickle, time
import numpy as np
import torch
torch.backends.cudnn.enabled = False
import torch.nn.functional as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_IN, _OUT = sys.stdin.buffer, sys.stdout.buffer
sys.stdout = sys.stderr   # anything printed by libraries goes to stderr, never into the message pipe


def read():
    return pickle.load(_IN)


def write(msg):
    pickle.dump(msg, _OUT, protocol=pickle.HIGHEST_PROTOCOL); _OUT.flush()


cfg = read()[1]
dev = torch.device(cfg['device'])
torch.manual_seed(cfg['seed'] + 17); np.random.seed(cfg['seed'] + 17)
if os.name == 'nt':   # same low priority as the trainer
    try:
        import ctypes; ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except Exception:
        pass
if cfg.get('engine_update'):
    import engine_update; engine_update.apply()
import ygoenv
from ygoai.utils import init_ygopro
from model import RNNAgent
try:
    from ygoenv.ygopro import ygopro_ygoenv as _YC
except Exception:
    _YC = None

os.chdir(cfg['cwd'])
deck, deck_names = init_ygopro('YGOPro-v1', 'english', cfg['deck'], cfg['code_list'], return_deck_names=True)
N, T = cfg['N'], cfg['T']


class MultiEnv:
    def __init__(self, envs, sizes): self.envs, self.sizes = envs, sizes
    def reset(self):
        outs = [e.reset() for e in self.envs]
        return ({k: np.concatenate([o[k] for o, _ in outs]) for k in outs[0][0]}, {'to_play': np.concatenate([i['to_play'] for _, i in outs])})
    def step(self, act):
        outs = []; o = 0
        for e, n in zip(self.envs, self.sizes):
            outs.append(e.step(act[o:o + n])); o += n
        obs = {k: np.concatenate([x[0][k] for x in outs]) for k in outs[0][0]}
        return (obs, np.concatenate([x[1] for x in outs]), np.concatenate([x[2] for x in outs]), np.concatenate([x[3] for x in outs]),
                {'to_play': np.concatenate([x[4]['to_play'] for x in outs])})


def make(n, d1, d2, th, seed):
    return ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=n, num_threads=th, seed=seed,
                       deck1=d1, deck2=d2, max_options=cfg['max_options'], n_history_actions=cfg['n_history_actions'],
                       async_reset=False, greedy_reward=False, play_mode='self', timeout=600, oppo_info=False)


threads, seed0, fd = cfg['threads'], cfg['seed0'], cfg['focus_deck']
if fd:
    h = N // 2; th = max(1, threads // 2)
    envs = MultiEnv([make(h, fd, deck, th, seed0), make(N - h, deck, fd, th, seed0 + 1)], [h, N - h])
else:
    envs = make(N, deck, deck, threads, seed0)
OBS_KEYS = ('cards_', 'global_', 'actions_', 'h_actions_')
model = RNNAgent().to(dev).eval()
if cfg.get('amp'):
    dt = torch.bfloat16
    enc = model.encoder; _f = enc.forward
    def _fwd(*a, **k):
        with torch.autocast(device_type=dev.type, dtype=dt):
            out = _f(*a, **k)
        return tuple(x.float() if torch.is_tensor(x) and x.is_floating_point() else x for x in out)
    enc.forward = _fwd

main_player = np.asarray(cfg['main_player'])
next_obs, info = envs.reset()
next_to_play = info['to_play']; next_done = np.zeros(N, bool)
r1, r2 = model.init_rnn_state(N, dev), model.init_rnn_state(N, dev)
ep_len = np.zeros(N, np.int64)
write(('ready', {'pid': os.getpid()}))

while True:
    try:
        msg = read()
    except EOFError:
        break
    if msg[0] == 'stop':
        break
    model.load_state_dict(msg[1], strict=False); rid = msg[2]
    t0 = time.time()
    init_r1 = tuple(x.detach().cpu().numpy() for x in r1); init_r2 = tuple(x.detach().cpu().numpy() for x in r2)
    obs_buf = {k: [] for k in OBS_KEYS}; dones_b, mains_b, acts_b, logp_b, rew_b, nd_b = [], [], [], [], [], []
    mem_b, seat_b, fin_b, done_lens = [], [], [], []; n_games = 0
    with torch.no_grad():
        for k in range(T):
            main = next_to_play == main_player
            o = {kk: torch.tensor(next_obs[kk], device=dev) for kk in OBS_KEYS}
            if cfg['hide_card_ids']: o['cards_'][..., :2] = 0
            if cfg['sil']:
                mt = torch.from_numpy(main).to(dev)[:, None]
                mem_b.append(torch.cat([torch.where(mt, r1[0], r2[0]), torch.where(mt, r1[1], r2[1])], -1)); seat_b.append(next_to_play.copy())
            (r1, r2), logits, value, _ = model.step(o, r1, r2, torch.from_numpy(main).to(dev), torch.from_numpy(next_done).to(dev))
            logits = logits.float()
            if not torch.isfinite(logits).all():
                write(('error', 'non-finite move scores during play')); sys.exit(3)
            g = -torch.log(-torch.log(torch.rand_like(logits).clamp_(1e-20, 1.0)))
            act = (logits + g).argmax(-1)
            lp = F.log_softmax(logits, -1).gather(1, act[:, None])[:, 0]
            for kk in OBS_KEYS: obs_buf[kk].append(o[kk])
            dones_b.append(next_done.copy()); mains_b.append(main); acts_b.append(act); logp_b.append(lp)
            next_obs, reward, term, trunc, info = envs.step(act.cpu().numpy().astype(np.int32))
            next_done = np.logical_or(term, trunc); next_to_play = info['to_play']
            rew_b.append(reward.astype(np.float32)); nd_b.append(next_done.copy())
            ep_len += 1
            if next_done.any():
                done_lens += list(ep_len[next_done]); n_games += int(next_done.sum()); ep_len[next_done] = 0
                if cfg['sil']:
                    tp_prev = seat_b[-1]
                    for i in np.nonzero(next_done)[0]:
                        fin_b.append((k, i, int(tp_prev[i]) if reward[i] > 0 else 1 - int(tp_prev[i])))
    out = dict(rid=rid,
               obs={kk: torch.stack(v).cpu().numpy() for kk, v in obs_buf.items()},
               dones=np.stack(dones_b), mains=np.stack(mains_b), acts=torch.stack(acts_b).cpu().numpy(), logp=torch.stack(logp_b).cpu().numpy(),
               rewards=np.stack(rew_b), next_dones=np.stack(nd_b), init_r1=init_r1, init_r2=init_r2,
               next_obs={kk: np.array(next_obs[kk]) for kk in OBS_KEYS}, next_to_play=np.array(next_to_play),
               mem=torch.stack(mem_b).cpu().numpy() if cfg['sil'] else None, seats=np.stack(seat_b) if cfg['sil'] else None, fin=fin_b,
               done_lens=[int(x) for x in done_lens], n_games=n_games, play_secs=time.time() - t0,
               engine_errors=int(_YC.engine_errors()) if _YC is not None and hasattr(_YC, 'engine_errors') else None,
               last_engine_error=str(_YC.last_engine_error()) if _YC is not None and hasattr(_YC, 'last_engine_error') and hasattr(_YC, 'engine_errors') and _YC.engine_errors() else '')
    try:
        write(('rollout', out))
    except (BrokenPipeError, OSError):
        break
