# PyTorch port of YGO Agent's cleanba.py self-play PPO (the settings used for ROLAD: gae + separate value per player + upgo,
# PPO clip 0.25 with dual clip 3.0, ent 0.01, vf 1.0, value-loss clip 1.0, grad clip 1.0, Adam eps 1e-5, gamma 1, lambda 0.95).
# Runs on an AMD/NVIDIA graphics card (device "cuda" in PyTorch, incl. ROCm) or the processor. Single process: collect a rollout,
# then learn from it. Hard guards: a bad (non-finite) update is never applied, a broken model is never saved or loaded.
# Saves .pt (model + optimiser + step) and a .flax_model copy so the old tools can still read it.
#   python train.py --deck run/decks --code-list run/code_list_ours.txt --checkpoint start.flax_model --ckpt-dir ../checkpoints
import argparse, os, sys, time, glob, re, json, math
import numpy as np
import torch
torch.backends.cudnn.enabled = False  # on AMD this is MIOpen, whose run-time kernel compiler is broken on Windows (gpu-check.log)
import torch.nn.functional as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import RNNAgent
from convert import load_into, save_flax, load_flax
from ppo import gae_sep, ppo_loss

p = argparse.ArgumentParser()
p.add_argument('--deck', required=True); p.add_argument('--code-list', required=True)
p.add_argument('--checkpoint', default=None, help='.pt or .flax_model to start from (newest finite one in --ckpt-dir wins if --resume)')
p.add_argument('--template', default=None, help='a .flax_model used as the layout when writing .flax_model copies')
p.add_argument('--ckpt-dir', default='checkpoints'); p.add_argument('--resume', action='store_true')
p.add_argument('--device', default='auto'); p.add_argument('--seed', type=int, default=0)
p.add_argument('--num-envs', type=int, default=64); p.add_argument('--env-threads', type=int, default=0)
p.add_argument('--num-steps', type=int, default=128); p.add_argument('--num-minibatches', type=int, default=8)
p.add_argument('--update-epochs', type=int, default=1)
p.add_argument('--lr', type=float, default=1e-4); p.add_argument('--ent-coef', type=float, default=0.01)
p.add_argument('--vf-coef', type=float, default=1.0); p.add_argument('--vloss-clip', type=float, default=1.0)
p.add_argument('--clip-coef', type=float, default=0.25); p.add_argument('--dual-clip-coef', type=float, default=3.0)
p.add_argument('--max-grad-norm', type=float, default=1.0); p.add_argument('--gamma', type=float, default=1.0)
p.add_argument('--gae-lambda', type=float, default=0.95); p.add_argument('--no-upgo', action='store_true')
p.add_argument('--save-every', type=int, default=500_000, help='moves between saves'); p.add_argument('--keep', type=int, default=3)
p.add_argument('--milestone', type=int, default=10_000_000, help='also keep one save per this many moves')
p.add_argument('--total-steps', type=int, default=10**12); p.add_argument('--max-minutes', type=float, default=0)
p.add_argument('--log-every', type=int, default=5, help='updates between log lines')
p.add_argument('--focus-deck', default=None, help='put this deck in every game: half the games it is player 1 (goes first), half player 2; the other deck is random from the folder')
p.add_argument('--eval-every', type=int, default=4_000_000, help='moves between self-tests (newest vs best so far); 0 = off')
p.add_argument('--eval-games', type=int, default=512); p.add_argument('--promote-at', type=float, default=0.55, help='newest becomes best at this game score or higher')
p.add_argument('--sil-coef', type=float, default=0.0, help='self-imitation: learn more from its own moves in games it won when it expected to lose (0 = off)')
p.add_argument('--sil-batches', type=int, default=4); p.add_argument('--sil-buffer', type=int, default=60000)
p.add_argument('--bc-coef', type=float, default=0.0, help='learn from the self-search worker (search_worker.py) choices (0 = off)')
p.add_argument('--bc-batches', type=int, default=4); p.add_argument('--bc-buffer', type=int, default=50000)
# Dec 20 (Belal: hard-opponent line tests stay on every test; fix the memorizing): with the hard opponent the planners send ~20
# shard files an hour instead of ~280, and --bc-batches 2 kept re-learning the same pool (match with it 70% -> 91%). Planner
# examples are now learned only as fast as new ones arrive: on average each example is used at most --bc-reuse times
# (about what 280 files/hour gave). Unused budget carries over, so a burst of new lines is learned right away. 0 = no cap.
p.add_argument('--bc-reuse', type=float, default=2.0)
p.add_argument('--demo-coef', type=float, default=0.0, help='learn from demonstrations: the lab\'s engine-tested turn-1 lines replayed in this engine (ckpt-dir/demos, synced from the hub); 0 = off')
p.add_argument('--demo-batches', type=int, default=1); p.add_argument('--demo-buffer', type=int, default=60000)
p.add_argument('--hide-card-ids', action='store_true', help='zero card ids in cards_ (behaviour of the original engine)')
p.add_argument('--adaptive-lr', type=int, default=1, help='1 = raise/lower the learning rate by itself to keep each update near --target-kl (standard KL-adaptive PPO)')
p.add_argument('--target-kl', type=float, default=0.005); p.add_argument('--lr-min', type=float, default=2e-5); p.add_argument('--lr-max', type=float, default=4e-4)
p.add_argument('--rollback-below', type=float, default=0.40, help='if newest scores below this vs best in a self-test, go back to best (0 = off)')
p.add_argument('--self-update', type=int, default=1, help='1 = when train.py changes on disk: save, then exit (code 3) so the launcher restarts the new version')
p.add_argument('--torch-threads', type=int, default=0, help='processor threads for learning (0 = all but 2)')
p.add_argument('--cloud-sync', type=int, default=1, help='1 = share the model with the cloud trainer/planners through the lab hub (data\\hub.json); 0 = off')
p.add_argument('--max-options', type=int, default=128); p.add_argument('--n-history-actions', type=int, default=32)   # Dec 6: cap was 24, which hid options 25+; up to 79 seen (declaring a card name); the model only computes the slots in use
args = p.parse_args()
CFG = dict(gamma=args.gamma, gae_lambda=args.gae_lambda, upgo=not args.no_upgo, clip_coef=args.clip_coef, dual_clip_coef=args.dual_clip_coef,
           vloss_clip=args.vloss_clip, ent_coef=args.ent_coef, vf_coef=args.vf_coef)

if args.device == 'auto':
    dev = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
else:
    dev = torch.device(args.device)
torch.manual_seed(args.seed); np.random.seed(args.seed)
if dev.type == 'cpu':
    torch.set_num_threads(args.torch_threads or max(1, (os.cpu_count() or 2) - 2))

import engine_update; engine_update.apply()   # a fixed engine waiting in win\engine-update goes in before the import
import ygoenv
from ygoai.utils import init_ygopro

os.makedirs(args.ckpt_dir, exist_ok=True)
LOG = open(os.path.join(args.ckpt_dir, 'train-gpu.log'), 'a', buffering=1)
# Dec 9 (Belal: speed training up): optional speed settings in <ckpt-dir>/speed.json, e.g. {"amp": "bf16", "overlap": true}.
#   amp: the card-reading part of the network (the encoder, most of the maths) runs in bfloat16 on the graphics card; memory,
#        move choice and value stay float32. overlap: a separate process (actor.py) plays the next batch while this one learns.
# No file (the cloud trainer) = both off. Editing the file restarts the trainer (like a code update) so changes take effect.
SPEED_PATH = os.path.join(args.ckpt_dir, 'speed.json')
try:
    SPEED = json.load(open(SPEED_PATH)) if os.path.exists(SPEED_PATH) else {}
except Exception:
    SPEED = {}
SPEED_MTIME = os.path.getmtime(SPEED_PATH) if os.path.exists(SPEED_PATH) else None
AMP = SPEED.get('amp') == 'bf16' and dev.type == 'cuda'
if AMP and not (hasattr(torch.cuda, 'is_bf16_supported') and torch.cuda.is_bf16_supported()):
    AMP = False
OVERLAP = bool(SPEED.get('overlap'))


def amp_wrap(m):
    """run m.encoder under bfloat16 autocast; its outputs go back to float32 for the memory and heads"""
    enc = m.encoder; f = enc.forward
    def fwd(*a, **k):
        with torch.autocast(device_type=dev.type, dtype=torch.bfloat16):
            out = f(*a, **k)
        return tuple(x.float() if torch.is_tensor(x) and x.is_floating_point() else x for x in out)
    enc.forward = fwd
    return m
def log(*a):
    s = time.strftime('%Y-%m-%d %H:%M:%S ') + ' '.join(str(x) for x in a)
    print(s, flush=True); LOG.write(s + '\n')


def finite_sd(sd):
    return all(torch.isfinite(v).all().item() for v in sd.values() if torch.is_floating_point(v))


def steps_from_name(path):
    m = re.search(r'_(\d+(?:\.\d+)?)M\b', os.path.basename(path))
    return int(float(m.group(1)) * 1_000_000) if m else 0


def flax_is_finite(path):
    d = load_flax(path)
    def walk(t):
        for v in t.values():
            if isinstance(v, dict):
                if not walk(v): return False
            elif isinstance(v, np.ndarray) and v.dtype.kind == 'f' and not np.isfinite(v).all():
                return False
        return True
    return walk(d['params'])


# ---------- model / optimiser / start point ----------
HUB = None; SYNC = None
if args.cloud_sync and args.resume:
    try:
        import hubsync; HUB = hubsync.before_resume(args.ckpt_dir, log)
    except Exception as e:
        log('cloud sync not started:', repr(e)[:150])
model = RNNAgent()
opt_state = None; global_step = 0; start_from = None; saved_lr = None
cands = []
if args.resume:
    cands += sorted(glob.glob(os.path.join(args.ckpt_dir, 'gpu_*.pt')), key=os.path.getmtime, reverse=True)
if args.checkpoint: cands.append(args.checkpoint)
for c in cands:
    try:
        if c.endswith('.pt'):
            ck = torch.load(c, map_location='cpu', weights_only=False)
            if not finite_sd(ck['model']): log('SKIP broken checkpoint (NaN weights):', c); continue
            model.load_state_dict(ck['model'], strict=False); opt_state = ck.get('optim'); global_step = int(ck.get('global_step', 0)); saved_lr = ck.get('lr')
        else:
            if not flax_is_finite(c): log('SKIP broken checkpoint (NaN weights):', c); continue
            load_into(model, c); global_step = steps_from_name(c)
        start_from = c; break
    except Exception as e:
        log('SKIP unreadable checkpoint', c, repr(e))
if start_from is None:
    sys.exit('No usable starting model found.')
template = args.template or (args.checkpoint if args.checkpoint and args.checkpoint.endswith('.flax_model') else None)
model.to(dev)
opt = torch.optim.Adam(model.parameters(), lr=args.lr, eps=1e-5)
if opt_state is not None:
    try: opt.load_state_dict(opt_state)
    except Exception as e: log('optimiser state not restored:', repr(e))
cur_lr = float(saved_lr) if (args.adaptive_lr and saved_lr) else args.lr   # the self-tuned rate carries over restarts
for g in opt.param_groups: g['lr'] = cur_lr
MY_MTIME = os.path.getmtime(os.path.abspath(__file__))
_DECK_ABS, _CL_ABS = os.path.abspath(args.deck), os.path.abspath(args.code_list)
def deck_sig():   # the deck folder and code list as loaded at start; a change (new opponents) restarts the trainer like a code update
    try:
        fs = sorted(glob.glob(os.path.join(_DECK_ABS, '*.ydk'))) if os.path.isdir(_DECK_ABS) else [_DECK_ABS]
        return tuple((os.path.basename(f), os.path.getsize(f), os.path.getmtime(f)) for f in fs + [_CL_ABS])
    except OSError:
        return None
DECK_SIG = deck_sig()
if HUB is not None and HUB.ok():
    try:
        hubsync.start_process(args.ckpt_dir); log('cloud sync on (separate process): saves go to the lab hub, cloud planner data comes back')
    except Exception as e:
        log('cloud sync process not started:', repr(e)[:150])
STOP_REQ = False
def _stop(*_):
    global STOP_REQ; STOP_REQ = True
try:
    import signal; signal.signal(signal.SIGTERM, _stop)
except Exception:
    pass
log(f'START from {os.path.basename(start_from)} at {global_step:,} moves | device {dev}'
    + (f' ({torch.cuda.get_device_name(0)})' if dev.type == 'cuda' else '')
    + (f' | speed: amp {"bf16" if AMP else "off"}, overlap {"on" if OVERLAP else "off"}' if SPEED else ''))
if SPEED.get('amp') and not AMP: log('speed.json asks for amp but bfloat16 is not available here - amp off')
if AMP: amp_wrap(model)

# ---------- environments (random deck pairs from the deck folder, self-play) ----------
deck, deck_names = init_ygopro('YGOPro-v1', 'english', args.deck, args.code_list, return_deck_names=True)
N, T, M = args.num_envs, args.num_steps, args.num_minibatches
assert N % M == 0, 'num-envs must be divisible by num-minibatches'
threads = args.env_threads or max(1, min(N, (os.cpu_count() or 2) - 2))
class MultiEnv:
    """Several ygoenv pools stepped as one (games concatenated in order)."""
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
                       deck1=d1, deck2=d2, max_options=args.max_options, n_history_actions=args.n_history_actions,
                       async_reset=False, greedy_reward=False, play_mode='self', timeout=600, oppo_info=False)


seed0 = args.seed or int(time.time()) % 100000
if args.focus_deck:
    assert args.focus_deck in deck_names, f'{args.focus_deck} not in {deck_names}'
if OVERLAP:
    envs = None   # actor.py runs the training games
elif args.focus_deck:
    h = N // 2; th = max(1, threads // 2)
    envs = MultiEnv([make(h, args.focus_deck, deck, th, seed0), make(N - h, deck, args.focus_deck, th, seed0 + 1)], [h, N - h])
else:
    envs = make(N, deck, deck, threads, seed0)
OBS_KEYS = ('cards_', 'global_', 'actions_', 'h_actions_')
log(f'decks {deck_names}' + (f' | {args.focus_deck} in every game' if args.focus_deck else '') + f' | {N} games at once on {threads} threads | {T} moves per batch | {M} minibatches')


def to_dev(obs):  # always a private copy (the engine may reuse its output buffers)
    o = {k: torch.tensor(obs[k], device=dev) for k in OBS_KEYS}
    if args.hide_card_ids: o['cards_'][..., :2] = 0
    return o


def save(final=False):
    sd = {k: v.detach().cpu() for k, v in model.state_dict().items()}
    if not finite_sd(sd):
        log('NOT SAVED: model has NaN weights (should never happen with the guards) - stopping'); sys.exit(2)
    tag = f'{global_step / 1e6:.1f}M'
    path = os.path.join(args.ckpt_dir, f'gpu_{int(time.time())}_{tag}.pt')
    tmp = path + '.tmp'
    torch.save({'model': sd, 'optim': opt.state_dict(), 'global_step': global_step, 'lr': cur_lr}, tmp); os.replace(tmp, path)
    fpath = None
    if template:
        fpath = os.path.join(args.ckpt_dir, f'{int(time.time())}_{tag}.flax_model')
        save_flax(sd, template, fpath)
    # prune: keep newest args.keep saves, plus the first save past each milestone
    pts = sorted(glob.glob(os.path.join(args.ckpt_dir, 'gpu_*.pt')), key=os.path.getmtime, reverse=True)
    seen_ms = set(); keep = set(pts[:args.keep])
    for q in sorted(pts, key=steps_from_name):
        ms = steps_from_name(q) // args.milestone
        if ms not in seen_ms: seen_ms.add(ms); keep.add(q)
    for q in pts:
        if q not in keep:
            try: os.remove(q)
            except OSError: pass
    fls = sorted([f for f in glob.glob(os.path.join(args.ckpt_dir, '*.flax_model')) if not os.path.basename(f).startswith('best')], key=os.path.getmtime, reverse=True)
    for q in fls[args.keep:]:
        try: os.remove(q)
        except OSError: pass
    log(f'Saved {os.path.basename(path)}' + (f' and {os.path.basename(fpath)}' if fpath else ''))



# ---------- self-test: newest vs best-so-far (AlphaZero-style gating; no outside judgement) ----------
best_path = os.path.join(args.ckpt_dir, 'best.pt')
best = RNNAgent()
if os.path.exists(best_path):
    best.load_state_dict(torch.load(best_path, map_location='cpu', weights_only=False)['model'], strict=False)
    best_step = int(torch.load(best_path, map_location='cpu', weights_only=False).get('global_step', 0))
else:   # first run with self-tests: the starting model is the first 'best' (saved so restarts keep it)
    best.load_state_dict({k: v.detach().cpu() for k, v in model.state_dict().items()}, strict=False); best_step = global_step
    torch.save({'model': {k: v.detach().cpu() for k, v in model.state_dict().items()}, 'global_step': global_step}, best_path)
best.to(dev).eval()
if AMP: amp_wrap(best)
eval_envs = None


def self_test():
    """Play eval_games full games, newest vs best, seats swapped every game. Returns newest's game score."""
    global eval_envs
    if eval_envs is None:
        ne = min(N, 128)
        if args.focus_deck:
            h = ne // 2; th = max(1, threads // 2)
            eval_envs = MultiEnv([make(h, args.focus_deck, deck, th, seed0 + 7), make(ne - h, deck, args.focus_deck, th, seed0 + 8)], [h, ne - h])
        else:
            eval_envs = make(ne, deck, deck, threads, seed0 + 7)
    E = sum(eval_envs.sizes) if isinstance(eval_envs, MultiEnv) else min(N, 128)
    model.eval()
    obs, info = eval_envs.reset()
    seat_new = np.array([i % 2 for i in range(E)])
    rn, rb = model.init_rnn_state(E, dev), best.init_rnn_state(E, dev)
    wins = []; steps = 0
    # Dec 15 (Belal: review): which deck newest played in each game, so the score can be split into ROLAD play and opponent play
    h_ = eval_envs.sizes[0] if isinstance(eval_envs, MultiEnv) else E
    focus_seat = np.array([0 if i < h_ else 1 for i in range(E)]); side = []
    with torch.no_grad():
        while len(wins) < args.eval_games and steps < 20000:
            tp = info['to_play']; use_new = torch.from_numpy(tp == seat_new).to(dev)
            o = to_dev(obs)
            outs = []
            for mm_, r in ((model, rn), (best, rb)):
                fa, fs, mask, _ = mm_.encoder(o)
                r2, h = mm_.lstm(r, fs)
                outs.append((r2, mm_.actor(h, fa, mask)))
            (rn2, ln), (rb2, lb) = outs
            rn = tuple(torch.where(use_new[:, None], x, y) for x, y in zip(rn2, rn))
            rb = tuple(torch.where(use_new[:, None], y, x) for x, y in zip(rb2, rb))
            act = torch.where(use_new[:, None], ln, lb).argmax(-1).cpu().numpy().astype(np.int32)
            obs, r, te, tr, info = eval_envs.step(act); steps += 1
            dn = np.logical_or(te, tr)
            for i in np.nonzero(dn)[0]:
                win_seat = int(tp[i]) if r[i] > 0 else 1 - int(tp[i])
                wins.append(win_seat == seat_new[i]); side.append(seat_new[i] == focus_seat[i]); seat_new[i] = 1 - seat_new[i]
            if dn.any():
                dd = torch.from_numpy(dn).to(dev)[:, None]
                rn = tuple(torch.where(dd, torch.zeros_like(x), x) for x in rn); rb = tuple(torch.where(dd, torch.zeros_like(x), x) for x in rb)
    global self_test_split
    w_, s_ = np.array(wins, bool), np.array(side, bool)
    self_test_split = (float(w_[s_].mean()) if s_.any() else float('nan'), int(s_.sum()), float(w_[~s_].mean()) if (~s_).any() else float('nan'), int((~s_).sum())) if args.focus_deck and wins else None
    return float(np.mean(wins)) if wins else 0.5, len(wins)


self_test_split = None


def promote():
    global best_step
    best.load_state_dict({k: v.detach().clone() for k, v in model.state_dict().items()}, strict=False); best_step = global_step
    sd = {k: v.detach().cpu() for k, v in model.state_dict().items()}
    torch.save({'model': sd, 'global_step': global_step}, best_path + '.tmp'); os.replace(best_path + '.tmp', best_path)
    if template: save_flax(sd, template, os.path.join(args.ckpt_dir, 'best.flax_model'))


# ---------- self-imitation (Oh et al. 2018): replay its own moves from games it won, weighted by how much better it did than it expected ----------
class SILBuffer:
    def __init__(self, cap):
        self.cap = cap; self.n = 0; self.pos = 0; self.data = None; self.pending = [[] for _ in range(N)]; self.rolls = {}
    def add_rollout(self, rid, obs_cpu, mem_cpu, acts_cpu, seats, valid):
        self.rolls[rid] = (obs_cpu, mem_cpu, acts_cpu)
        for t in range(seats.shape[0]):
            for i in np.nonzero(valid[t])[0]:
                self.pending[i].append((rid, t, int(seats[t, i])))
        for old in [r for r in self.rolls if r < rid - 5]: del self.rolls[old]
    def finish(self, i, win_seat):
        keep = [(r, t) for r, t, sseat in self.pending[i] if sseat == win_seat and r in self.rolls]
        self.pending[i] = []
        for r, t in keep: self._put(r, t, i)
    def _put(self, r, t, i):
        obs_cpu, mem_cpu, acts_cpu = self.rolls[r]
        if self.data is None:
            self.data = {k: np.zeros((self.cap,) + v.shape[2:], v.dtype) for k, v in obs_cpu.items()}
            self.mem = np.zeros((self.cap, mem_cpu.shape[-1]), np.float32); self.act = np.zeros(self.cap, np.int64)
        j = self.pos
        for k, v in obs_cpu.items(): self.data[k][j] = v[t, i]
        self.mem[j] = mem_cpu[t, i]; self.act[j] = acts_cpu[t, i]
        self.pos = (self.pos + 1) % self.cap; self.n = min(self.n + 1, self.cap)
    def sample(self, b):
        idx = np.random.randint(0, self.n, b)
        o = {k: torch.from_numpy(v[idx]).to(dev) for k, v in self.data.items()}
        mem = torch.from_numpy(self.mem[idx]).to(dev); H = mem.shape[1] // 2
        return o, (mem[:, :H].contiguous(), mem[:, H:].contiguous()), torch.from_numpy(self.act[idx]).to(dev)


sil = SILBuffer(args.sil_buffer) if args.sil_coef > 0 else None
sil_stats = []


def sil_update():
    if sil is None or sil.n < 2048: return
    model.train()
    for _ in range(args.sil_batches):
        o, mem, a = sil.sample(512)
        fa, fs, mask, _ = model.encoder(o)
        _, h = model.lstm(mem, fs)
        logits = model.actor(h, fa, mask).float(); v = model.critic(h)[:, 0].float()
        logp = F.log_softmax(logits, -1).gather(1, a[:, None])[:, 0]
        adv = (1.0 - v).clamp(min=0)          # return is +1 (it won); only learn where that beat its own estimate
        loss = args.sil_coef * (-(logp * adv.detach()).mean() + 0.01 * 0.5 * (adv ** 2).mean())
        opt.zero_grad(set_to_none=True)
        if not torch.isfinite(loss): continue
        loss.backward()
        gn = torch.nn.utils.clip_grad_norm_(model.parameters(), args.max_grad_norm)
        if not torch.isfinite(gn): opt.zero_grad(set_to_none=True); continue
        opt.step(); sil_stats.append([loss.item(), adv.mean().item()])


# ---------- expert iteration: learn the moves the self-search worker found better (its own policy + value, no outside input) ----------
# Dec 6: planner shards made before the engine fixes (deck picks showed the wrong card; deck order was visible) teach wrong
# card features, so only shards from after the fixed engine reached every planner are used.
SHARD_MIN_MS = 1796575800000   # 2026-12-06 16:50 UTC


def shard_ms(f):
    m = re.match(r'(?:shard|demo)_(\d{13})', os.path.basename(f))
    return int(m.group(1)) if m else 0


class BCBuffer:
    def __init__(self, cap, folder, pattern='shard_*.npz', min_ms=None):
        self.cap = cap; self.folder = folder; self.pattern = pattern; self.min_ms = SHARD_MIN_MS if min_ms is None else min_ms
        self.seen = set(); self.n = 0; self.pos = 0; self.data = None; self.added = 0; self.used = 0
    def refresh(self):
        new = [f for f in sorted(glob.glob(os.path.join(self.folder, self.pattern))) if f not in self.seen and shard_ms(f) >= self.min_ms]
        for f in new[-50:]:
            self.seen.add(f)
            try:
                with np.load(f) as zf: z = {k: zf[k] for k in list(OBS_KEYS) + ['mem', 'act']}   # read each array once (zf[k] re-reads the file every time)
                A = args.max_options; na = z['actions_'].shape[1]   # shards from engines with a different option cap: pad (empty options) or cut
                if na < A: z['actions_'] = np.concatenate([z['actions_'], np.zeros((len(z['actions_']), A - na) + z['actions_'].shape[2:], z['actions_'].dtype)], 1)
                elif na > A: z['actions_'] = z['actions_'][:, :A]
                if self.data is None:
                    self.data = {k: np.zeros((self.cap,) + z[k].shape[1:], z[k].dtype) for k in OBS_KEYS}
                    self.mem = np.zeros((self.cap, z['mem'].shape[1]), np.float32); self.act = np.zeros(self.cap, np.int64)
                m = len(z['act']); idx = (self.pos + np.arange(m)) % self.cap
                for k in OBS_KEYS: self.data[k][idx] = z[k]
                self.mem[idx] = z['mem']; self.act[idx] = z['act']
                self.pos = (self.pos + m) % self.cap; self.n = min(self.n + m, self.cap); self.added += m
            except Exception as ex:
                log('bad search shard', os.path.basename(f), repr(ex)[:120])
    def sample(self, b):
        idx = np.random.randint(0, self.n, b)
        o = {k: torch.from_numpy(v[idx]).to(dev) for k, v in self.data.items()}
        if args.hide_card_ids: o['cards_'][..., :2] = 0
        mem = torch.from_numpy(self.mem[idx]).to(dev); H = mem.shape[1] // 2
        return o, (mem[:, :H].contiguous(), mem[:, H:].contiguous()), torch.from_numpy(self.act[idx]).to(dev)


# Dec 6: games ended by an engine error (they used to abort the whole process) and the 3-hourly bug check
try:
    from ygoenv.ygopro import ygopro_ygoenv as _YC
except Exception:
    _YC = None
_last_err = [0]


ACTOR_ERR = {'n': None, 'last': ''}


def engine_err_note():
    if OVERLAP:
        if ACTOR_ERR['n'] is None: return ''
        n = ACTOR_ERR['n']
        if n != _last_err[0]:
            log(f'ENGINE ERROR (game ended, {n} so far): {ACTOR_ERR["last"]}'); _last_err[0] = n
        return f' engine_err={n}'
    if _YC is None or not hasattr(_YC, 'engine_errors'): return ''
    n = int(_YC.engine_errors())
    if n != _last_err[0]:
        log(f'ENGINE ERROR (game ended, {n} so far): {_YC.last_engine_error()}'); _last_err[0] = n
    return f' engine_err={n}'


BUGCHECK = dict(proc=None, last=0.0)


def bugcheck_tick():
    """every 3 h (and at start): run bugcheck.py --mode quick in the background on this machine's engine, newest model and
    newest recorded examples; it writes ckpt/bugcheck.log and posts its PASS/FAIL line to the hub log"""
    if BUGCHECK['proc'] is not None and BUGCHECK['proc'].poll() is None: return
    if time.time() - BUGCHECK['last'] < 3 * 3600: return
    BUGCHECK['last'] = time.time()
    try:
        import subprocess
        here = os.path.dirname(os.path.abspath(__file__))
        run = os.path.dirname(os.path.abspath(args.deck))
        models = sorted(glob.glob(os.path.join(args.ckpt_dir, 'gpu_*.pt')), key=os.path.getmtime)
        shards = sorted(glob.glob(os.path.join(args.ckpt_dir, 'search', 'shard_*.npz')), key=os.path.getmtime)[-8:]
        shards += sorted(glob.glob(os.path.join(args.ckpt_dir, 'demos', 'demo_*.npz')), key=os.path.getmtime)[-2:]
        shards = [f for f in shards if shard_ms(f) >= SHARD_MIN_MS or os.path.basename(f).startswith('demo_')]
        cmd = [sys.executable, os.path.join(here, 'bugcheck.py'), '--run', run, '--mode', 'quick', '--who', 'pc' if os.name == 'nt' else 'gh',
               '--hub', '--report', os.path.join(args.ckpt_dir, 'bugcheck.json'), '--train-log', os.path.join(args.ckpt_dir, 'train-gpu.log')]
        if models: cmd += ['--model', models[-1]]
        if shards: cmd += ['--shards'] + shards
        flags = (0x00004000 | 0x08000000) if os.name == 'nt' else 0   # below normal priority, no window
        BUGCHECK['proc'] = subprocess.Popen(cmd, stdout=open(os.path.join(args.ckpt_dir, 'bugcheck.log'), 'a'), stderr=subprocess.STDOUT,
                                            cwd=run, creationflags=flags, env=dict(os.environ, OMP_NUM_THREADS='1'))
    except Exception as ex:
        log('bug check could not start:', repr(ex)[:200])


bcb = BCBuffer(args.bc_buffer, os.path.join(args.ckpt_dir, 'search')) if args.bc_coef > 0 else None
bc_stats = []
# demonstrations: the old lab's engine-tested turn-1 lines replayed in this engine (made in the cloud with a recent model, so
# each example carries that model's memory). A separate, capped stream next to self-play: it nudges, it does not dictate.
dmb = BCBuffer(args.demo_buffer, os.path.join(args.ckpt_dir, 'demos'), 'demo_*.npz', 0) if args.demo_coef > 0 else None
demo_stats = []


def bc_update(buf=None, coef=None, batches=None, stats=None):
    buf = bcb if buf is None else buf; coef = args.bc_coef if coef is None else coef
    batches = args.bc_batches if batches is None else batches; stats = bc_stats if stats is None else stats
    if buf is None: return
    buf.refresh()
    if buf.n < 512: return
    model.train()
    for _ in range(batches):
        if buf is bcb and args.bc_reuse > 0 and buf.used + 512 > args.bc_reuse * buf.added: break   # no new lines to learn yet
        buf.used += 512
        o, mem, a = buf.sample(512)
        fa, fs, mask, _ = model.encoder(o)
        _, h = model.lstm(mem, fs)
        logits = model.actor(h, fa, mask).float()
        logp = F.log_softmax(logits, -1).gather(1, a[:, None])[:, 0]
        loss = -coef * logp.mean()
        opt.zero_grad(set_to_none=True)
        if not torch.isfinite(loss): continue
        loss.backward()
        gn = torch.nn.utils.clip_grad_norm_(model.parameters(), args.max_grad_norm)
        if not torch.isfinite(gn): opt.zero_grad(set_to_none=True); continue
        opt.step(); stats.append([loss.item(), float(logp.exp().mean())])

# ---------- main loop ----------
main_player = np.concatenate([np.zeros(N // 2, np.int64), np.ones(N - N // 2, np.int64)]); np.random.shuffle(main_player)
ACTOR = None
if OVERLAP:
    import subprocess, pickle, atexit
    _aerr = open(os.path.join(args.ckpt_dir, 'actor-err.log'), 'a', buffering=1)
    ACTOR = subprocess.Popen([sys.executable, '-u', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'actor.py')],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=_aerr, cwd=os.getcwd())
    def _actor_stop():
        try: ACTOR.kill()
        except Exception: pass
    atexit.register(_actor_stop)
    def actor_send(msg):
        pickle.dump(msg, ACTOR.stdin, protocol=pickle.HIGHEST_PROTOCOL); ACTOR.stdin.flush()
    def actor_read():
        try:
            return pickle.load(ACTOR.stdout)
        except Exception as e:
            return ('error', f'actor process ended ({repr(e)[:120]}; exit code {ACTOR.poll()}) - see actor-err.log')
    actor_send(('init', dict(device=str(dev), seed=args.seed or int(time.time()) % 100000, engine_update=False, cwd=os.getcwd(),
                             deck=args.deck, code_list=args.code_list, N=N, T=T, max_options=args.max_options, n_history_actions=args.n_history_actions,
                             threads=threads, seed0=seed0, focus_deck=args.focus_deck, amp=AMP, main_player=main_player.tolist(),
                             hide_card_ids=bool(args.hide_card_ids), sil=sil is not None)))
    m0 = actor_read()
    if m0[0] != 'ready':
        log('actor (play process) failed to start:', str(m0)[:300]); sys.exit(3)
    actor_send(('weights', {k: v.detach().cpu() for k, v in model.state_dict().items()}, 1))
    log('play-and-learn overlap on: actor.py plays the next batch while this process learns')
else:
    next_obs, info = envs.reset()
    next_to_play = info['to_play']; next_done = np.zeros(N, bool)
    r1, r2 = model.init_rnn_state(N, dev), model.init_rnn_state(N, dev)
t_start = time.time(); last_save = global_step; last_eval = global_step; update = 0; skipped = 0
ep_len = np.zeros(N, np.int64); done_lens = []; n_games = 0
stats = []
while global_step < args.total_steps:
    update += 1; t0 = time.time()
    if OVERLAP:   # the batch the actor played while the last update was learning (one update older); send it the new weights
        msg = actor_read()
        if msg[0] != 'rollout':
            log('actor (play process) problem:', str(msg[1])[:300], '- saving and restarting'); save(); sys.exit(3)
        R = msg[1]
        actor_send(('weights', {k: v.detach().cpu() for k, v in model.state_dict().items()}, update + 1))
        init_r1 = tuple(torch.from_numpy(x).to(dev) for x in R['init_r1']); init_r2 = tuple(torch.from_numpy(x).to(dev) for x in R['init_r2'])
        obs_all = {k: torch.from_numpy(v).to(dev) for k, v in R['obs'].items()}
        global_step += N * T
        done_lens += R['done_lens']; n_games += R['n_games']
        ACTOR_ERR['n'] = R['engine_errors']; ACTOR_ERR['last'] = R['last_engine_error']
        if sil is not None:
            sil.add_rollout(update, R['obs'], R['mem'], R['acts'], R['seats'], ~R['dones'])
            for (k_end, i, win) in R['fin']:
                mine = [(r, t, sseat) for (r, t, sseat) in sil.pending[i] if r < update or t <= k_end]
                later = [(r, t, sseat) for (r, t, sseat) in sil.pending[i] if r == update and t > k_end]
                sil.pending[i] = mine; sil.finish(i, win); sil.pending[i] = later
        dones = torch.from_numpy(R['dones']).to(dev); mains = torch.from_numpy(R['mains']).to(dev)
        acts = torch.from_numpy(R['acts']).to(dev); old_logp = torch.from_numpy(R['logp']).to(dev)
        rewards = R['rewards']; next_dones = R['next_dones']; mains_np = R['mains']
        next_to_play = R['next_to_play']; next_obs = R['next_obs']
        t_roll = time.time() - t0   # time spent waiting for the actor (near 0 when play is fully hidden behind learning)
    if not OVERLAP:   # play the batch here, then learn from it (the cloud trainer, and the PC without overlap)
        init_r1 = tuple(x.clone() for x in r1); init_r2 = tuple(x.clone() for x in r2)
        obs_buf = {k: [] for k in OBS_KEYS}; dones_b, mains_b, acts_b, logp_b, rew_b, nd_b = [], [], [], [], [], []; mem_b, seat_b, fin_b = [], [], []
        model.eval()
        with torch.no_grad():
            for k in range(T):
                main = next_to_play == main_player
                o = to_dev(next_obs)
                if sil is not None:
                    mt = torch.from_numpy(main).to(dev)[:, None]
                    mem_b.append(torch.cat([torch.where(mt, r1[0], r2[0]), torch.where(mt, r1[1], r2[1])], -1)); seat_b.append(next_to_play.copy())
                (r1, r2), logits, value, _ = model.step(o, r1, r2, torch.from_numpy(main).to(dev), torch.from_numpy(next_done).to(dev))
                logits = logits.float()
                if not torch.isfinite(logits).all():
                    log('non-finite move scores during play - stopping so nothing broken gets saved'); sys.exit(3)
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
                    if sil is not None:
                        tp_prev = seat_b[-1]
                        for i in np.nonzero(next_done)[0]:
                            fin_b.append((k, i, int(tp_prev[i]) if reward[i] > 0 else 1 - int(tp_prev[i])))
        global_step += N * T
        if sil is not None:   # hand this rollout to the self-imitation buffer; finished games release their winners' moves
            obs_cpu = {kk: torch.stack(v).cpu().numpy() for kk, v in obs_buf.items()}
            sil.add_rollout(update, obs_cpu, torch.stack(mem_b).cpu().numpy(), torch.stack(acts_b).cpu().numpy(), np.stack(seat_b), ~np.stack(dones_b))
            # pending entries were added for the whole rollout; games that ended mid-rollout must only keep their own steps
            for (k_end, i, win) in fin_b:
                mine = [(r, t, sseat) for (r, t, sseat) in sil.pending[i] if r < update or t <= k_end]
                later = [(r, t, sseat) for (r, t, sseat) in sil.pending[i] if r == update and t > k_end]
                sil.pending[i] = mine; sil.finish(i, win); sil.pending[i] = later
        t_roll = time.time() - t0

    # ----- learn -----
    model.train(); t1 = time.time()
    if not OVERLAP:
        obs_all = {k: torch.stack(v) for k, v in obs_buf.items()}               # (T, N, ...)
        dones = torch.from_numpy(np.stack(dones_b)).to(dev); mains = torch.from_numpy(np.stack(mains_b)).to(dev)
        acts = torch.stack(acts_b); old_logp = torch.stack(logp_b)
        rewards = np.stack(rew_b); next_dones = np.stack(nd_b); mains_np = np.stack(mains_b)
    next_main = torch.from_numpy(main_player == next_to_play).to(dev)
    nobs = to_dev(next_obs)
    upd = []
    for ep in range(args.update_epochs):
        perm = torch.randperm(N)
        for idx in perm.chunk(M):
            idx_d = idx.to(dev); B = len(idx)
            ob = {k: v[:, idx_d].reshape(T * B, *v.shape[2:]) for k, v in obs_all.items()}
            d = dones[:, idx_d].reshape(-1); mm = mains[:, idx_d].reshape(-1)
            ir1 = tuple(x[idx_d] for x in init_r1); ir2 = tuple(x[idx_d] for x in init_r2)
            ix = idx.numpy()
            loss, (pg_l, v_l, e_l, kl) = ppo_loss(model, ob, ir1, ir2, d, mm, {k: v[idx_d] for k, v in nobs.items()}, next_main[idx_d],
                                                  acts[:, idx_d].reshape(-1), old_logp[:, idx_d].reshape(-1), rewards[:, ix],
                                                  next_dones[:, ix], mains_np[:, ix], T, B, CFG)
            opt.zero_grad(set_to_none=True)
            if not torch.isfinite(loss):
                skipped += 1; continue
            loss.backward()
            gn = torch.nn.utils.clip_grad_norm_(model.parameters(), args.max_grad_norm)
            if not torch.isfinite(gn):
                skipped += 1; opt.zero_grad(set_to_none=True); continue
            opt.step()
            upd.append([loss.item(), pg_l.item(), v_l.item(), e_l.item(), kl.item()])
    sil_update()
    bc_update()
    if dmb is not None: bc_update(dmb, args.demo_coef, args.demo_batches, demo_stats)
    bugcheck_tick()
    t_learn = time.time() - t1
    if upd: stats.append(np.mean(upd, 0))
    if args.adaptive_lr and upd:   # KL-adaptive learning rate: small steps -> bigger rate, too-big steps -> smaller rate
        kl_it = float(np.mean([u[4] for u in upd]))
        if kl_it > 2 * args.target_kl: cur_lr = max(args.lr_min, cur_lr / 1.2)
        elif kl_it < args.target_kl / 2: cur_lr = min(args.lr_max, cur_lr * 1.1)
        for g in opt.param_groups: g['lr'] = cur_lr
    if update % args.log_every == 0:
        el = time.time() - t_start
        s = np.mean(stats, 0) if stats else [float('nan')] * 5; stats = []
        sps = int((update * N * T) / el)
        log(f'global_step={global_step:,} SPS={sps} games={n_games} avg_len={np.mean(done_lens[-500:]) if done_lens else 0:.0f} '
            f'loss={s[0]:.4f} pg={s[1]:.4f} v={s[2]:.4f} ent={s[3]:.3f} kl={s[4]:.4f} skipped_updates={skipped} '
            f'lr={cur_lr:.2e} play={t_roll:.1f}s learn={t_learn:.1f}s' + (f' sil_buf={sil.n} sil_adv={np.mean([x[1] for x in sil_stats[-50:]]) if sil_stats else 0:.3f}' if sil is not None else '') + (f' search_buf={bcb.n} search_reuse={bcb.used / max(bcb.added, 1):.2f} search_match={np.mean([x[1] for x in bc_stats[-50:]]) if bc_stats else 0:.3f}' if bcb is not None else '') + (f' demo_buf={dmb.n} demo_match={np.mean([x[1] for x in demo_stats[-50:]]) if demo_stats else 0:.3f}' if dmb is not None else '') + engine_err_note())
    if global_step - last_save >= args.save_every:
        save(); last_save = global_step
    if args.eval_every and global_step - last_eval >= args.eval_every:
        last_eval = global_step; te0 = time.time()
        sc, ng = self_test()
        se = (sc * (1 - sc) / max(ng, 1)) ** 0.5
        msg = f'SELF-TEST newest ({global_step / 1e6:.1f}M) vs best ({best_step / 1e6:.1f}M): {100 * sc:.1f}% +/- {100 * se:.1f} over {ng} games ({time.time() - te0:.0f}s)'
        if self_test_split: msg += f' [newest as {args.focus_deck} {100 * self_test_split[0]:.1f}% of {self_test_split[1]}, as the opponent deck {100 * self_test_split[2]:.1f}% of {self_test_split[3]}]'
        if sc >= args.promote_at:
            promote(); msg += ' -> newest is the new best'
        elif args.rollback_below and sc < args.rollback_below:   # clearly worse than its own best: go back to best
            model.load_state_dict({k: v.detach().clone() for k, v in best.state_dict().items()}, strict=False); opt.state.clear()
            cur_lr = max(args.lr_min, cur_lr / 2)
            for g in opt.param_groups: g['lr'] = cur_lr
            msg += f' -> rolled back to best, learning rate halved to {cur_lr:.1e}'
        else:
            msg += ' -> best stays'
        log(msg)
        with open(os.path.join(args.ckpt_dir, 'self-tests.log'), 'a') as f: f.write(time.strftime('%Y-%m-%d %H:%M ') + msg + '\n')
    if args.max_minutes and time.time() - t_start > args.max_minutes * 60:
        break
    if STOP_REQ:   # asked to stop (e.g. a cloud trainer handing over to the PC): the final save below keeps everything
        log('stop requested - saving and exiting'); break
    if args.self_update and os.path.getmtime(os.path.abspath(__file__)) != MY_MTIME:
        save(); log('train.py changed on disk - saved, restarting with the new version'); sys.exit(3)
    if args.self_update and (os.path.getmtime(SPEED_PATH) if os.path.exists(SPEED_PATH) else None) != SPEED_MTIME:
        save(); log('speed.json changed - saved, restarting with the new speed settings'); sys.exit(3)
    if args.self_update and DECK_SIG is not None and deck_sig() not in (None, DECK_SIG):
        save(); log('decks or code list changed on disk - saved, restarting to load them'); sys.exit(3)
save(final=True)
log('done')
