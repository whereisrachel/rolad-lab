# Self-search worker (expert iteration, AlphaZero-style; uses only the model's own policy and value).
# Loop: take the newest saved model -> deal games with ROLAD going first (its turn 1 is planned) or second (its turn 2 is
# planned) -> at each of those decisions try the model's top-k moves plus a few random ones, finish the turn with the
# model's own play, judge it with the model's own value, keep the best -> write (position, memory, chosen move) shards
# that train.py learns from (--bc-coef). Several games are planned in lockstep so the graphics card works in big batches.
#   python search_worker.py --deck run/decks --code-list run/code_list_ours.txt --ckpt-dir ../checkpoints-gpu --focus-deck final-br
import argparse, os, sys, glob, time
# supervisor: the real worker runs as a child so that a hard exit (driver/runtime) still leaves its exit code in the crash log
if os.environ.get('SW_CHILD') != '1':
    import subprocess
    _ck = sys.argv[sys.argv.index('--ckpt-dir') + 1] if '--ckpt-dir' in sys.argv else '.'
    _t0 = time.time()
    _p = subprocess.Popen([sys.executable, '-u', os.path.abspath(__file__)] + sys.argv[1:], env=dict(os.environ, SW_CHILD='1'))
    import signal
    def _fwd(*_):   # stopping the supervisor also stops the real worker (it was left running before)
        try: _p.terminate()
        except Exception: pass
    for _sg in (signal.SIGTERM, signal.SIGINT):
        try: signal.signal(_sg, _fwd)
        except Exception: pass
    _rc = _p.wait()
    if _rc != 0:
        with open(os.path.join(os.path.abspath(_ck), 'search-worker-crash.log'), 'a') as _f:
            _f.write(time.strftime('%Y-%m-%d %H:%M:%S') + f' worker process ended with exit code {_rc} (0x{_rc & 0xFFFFFFFF:08X}) after {time.time() - _t0:.0f}s\n')
    sys.exit(_rc)
if os.name == 'nt':   # run below normal priority even if the launcher set it on the supervisor only
    try:
        import ctypes; ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except Exception:
        pass
import numpy as np, torch
torch.backends.cudnn.enabled = False
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import RNNAgent
import engine_update; engine_update.apply()   # a fixed engine waiting in win\engine-update goes in before the import
import ygoenv
from ygoenv.ygopro import ygopro_ygoenv as YCORE
from ygoai.utils import init_ygopro

p = argparse.ArgumentParser()
p.add_argument('--deck', required=True); p.add_argument('--code-list', required=True); p.add_argument('--ckpt-dir', required=True)
p.add_argument('--focus-deck', default='final-br'); p.add_argument('--k', type=int, default=4); p.add_argument('--extra', type=int, default=2)
p.add_argument('--parallel', type=int, default=4, help='games planned in lockstep')
p.add_argument('--shard-games', type=int, default=8); p.add_argument('--reload-games', type=int, default=16)
p.add_argument('--device', default='auto'); p.add_argument('--seed', type=int, default=0); p.add_argument('--max-games', type=int, default=10**9)
p.add_argument('--keep-shards', type=int, default=400)
p.add_argument('--traj-every', type=int, default=2, help='every Nth batch uses whole-turn sampling: N tries of the whole planned turn, keep the best (0 = off)')
p.add_argument('--traj-temp', type=float, default=1.0); p.add_argument('--traj-rounds', type=int, default=2, help='tries per deal = rounds x (k+extra+1)'); p.add_argument('--traj-playout', type=int, default=1, help='1 = finish each try to the end of the game (both sides top move) and judge by the result')
p.add_argument('--second', type=int, default=1, help='1 = alternate: ROLAD first (plan its turn 1) / ROLAD second (plan its turn 2)')
p.add_argument('--opp-plan', type=float, default=0.5, help='share of games that plan the opponent instead: its turn 1 when it goes first, '
               'its responses (hand traps) on ROLAD\'s turn 1 when it goes second - so the opponents learn to play like strong players')
a = p.parse_args()
a.deck, a.code_list, a.ckpt_dir = os.path.abspath(a.deck), os.path.abspath(a.code_list), os.path.abspath(a.ckpt_dir)
dev = torch.device('cuda' if (a.device == 'auto' and torch.cuda.is_available()) else ('cpu' if a.device == 'auto' else a.device))
if dev.type == 'cpu': torch.set_num_threads(2)

# only one worker at a time (a second one exits): exclusive lock held for the life of the process
_lockf = open(os.path.join(a.ckpt_dir, 'search-worker.lock'), 'a+')
try:
    if os.name == 'nt':
        import msvcrt; _lockf.seek(0); msvcrt.locking(_lockf.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl; fcntl.flock(_lockf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    print('another search worker is already running - exiting'); sys.exit(0)
# Dec 9 (Belal: speed training up): while <ckpt-dir>/search-worker.off exists this worker plans nothing and leaves the PC to the
# trainer - the cloud planners now make more practice games than the PC takes in. It only keeps the search folder trimmed
# (the cloud shards keep arriving) and goes back to planning when the file is deleted or this file is updated.
_OFF = os.path.join(a.ckpt_dir, 'search-worker.off')
if os.path.exists(_OFF):
    _me = os.path.getmtime(os.path.abspath(__file__)); _sd = os.path.join(a.ckpt_dir, 'search')
    print(time.strftime('%Y-%m-%d %H:%M:%S ') + 'paused (search-worker.off exists): not planning, only trimming the search folder', flush=True)
    while os.path.exists(_OFF) and os.path.getmtime(os.path.abspath(__file__)) == _me:
        for _f in sorted(glob.glob(os.path.join(_sd, 'shard_*.npz')))[:-a.keep_shards]:
            try: os.remove(_f)
            except OSError: pass
        time.sleep(60)
    print(time.strftime('%Y-%m-%d %H:%M:%S ') + 'pause ended - restarting', flush=True); sys.exit(0)
# crash capture: native crashes (engine / graphics driver) and Python errors go to files that are appended, never overwritten
import faulthandler, traceback, atexit
_crashf = open(os.path.join(a.ckpt_dir, 'search-worker-crash.log'), 'a', buffering=1)
_crashf.write(time.strftime('%Y-%m-%d %H:%M:%S') + f' pid {os.getpid()} started\n'); faulthandler.enable(file=_crashf, all_threads=True)
def _hook(t, v, tb):
    _crashf.write(time.strftime('%Y-%m-%d %H:%M:%S') + ' python error:\n' + ''.join(traceback.format_exception(t, v, tb))); _crashf.flush()
    sys.__excepthook__(t, v, tb)
sys.excepthook = _hook
# native messages (graphics runtime, engine) printed just before a hard exit also land in an appended file
_errf = open(os.path.join(a.ckpt_dir, 'search-worker-stderr.log'), 'a', buffering=1)
_errf.write(time.strftime('%Y-%m-%d %H:%M:%S') + f' pid {os.getpid()} stderr follows\n')
try:
    sys.stderr.flush(); os.dup2(_errf.fileno(), 2); sys.stderr = _errf
    if os.name == 'nt':   # native code writes to the Windows handle, not the C file descriptor
        import ctypes, msvcrt; ctypes.windll.kernel32.SetStdHandle(-12, msvcrt.get_osfhandle(2))
except OSError:
    pass
atexit.register(lambda: _crashf.write(time.strftime('%Y-%m-%d %H:%M:%S') + f' pid {os.getpid()} exited normally\n'))
os.chdir(os.path.dirname(a.deck))   # card scripts are read from ./script next to the decks folder
deck, deck_names = init_ygopro('YGOPro-v1', 'english', a.deck, a.code_list, return_deck_names=True)
opps = [d for d in deck_names if d != a.focus_deck] + [a.focus_deck]   # random opponent each game, mirror included
out_dir = os.path.join(a.ckpt_dir, 'search'); os.makedirs(out_dir, exist_ok=True)
K = ('cards_', 'global_', 'actions_', 'h_actions_')
rng = np.random.default_rng(a.seed or int(time.time()))
C = a.k + a.extra
LOG = open(os.path.join(a.ckpt_dir, 'search-worker.log'), 'a', buffering=1)
def log(*x):
    s = time.strftime('%Y-%m-%d %H:%M:%S ') + ' '.join(str(y) for y in x); print(s, flush=True); LOG.write(s + '\n')


def restart_trainer_after_next_save():
    """one-time helper: if restart-trainer.request exists, stop the trainer right after its next save; the launcher then
    restarts it (30 s) with the updated train.py. Only needed for trainers that predate train.py's own self-update."""
    req = os.path.join(a.ckpt_dir, 'restart-trainer.request')
    if os.name != 'nt' or not os.path.exists(req): return
    import threading, subprocess
    t_req = time.time()
    def run():
        while True:
            time.sleep(10)
            pts = glob.glob(os.path.join(a.ckpt_dir, 'gpu_*.pt'))
            if pts and max(os.path.getmtime(x) for x in pts) > t_req + 5:
                time.sleep(20)   # let the .flax_model copy and pruning finish
                cmd = r"Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*trainer\train.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
                try:
                    subprocess.run(['powershell', '-NoProfile', '-Command', cmd], timeout=120)
                    os.remove(req); log('stopped the trainer right after its save; the launcher restarts it with the updated train.py')
                except Exception as ex:
                    log('could not restart the trainer:', repr(ex)[:200])
                return
    threading.Thread(target=run, daemon=True).start()
    log('trainer restart requested: will stop it right after its next save')


def newest_model():
    for path in sorted(glob.glob(os.path.join(a.ckpt_dir, 'gpu_*.pt')), key=os.path.getmtime, reverse=True):
        try:
            ck = torch.load(path, map_location='cpu', weights_only=False)
            if all(torch.isfinite(v).all() for v in ck['model'].values() if torch.is_floating_point(v)):
                m = RNNAgent(); m.load_state_dict(ck['model'], strict=False); return m.to(dev).eval(), os.path.basename(path)
        except Exception:
            continue
    return None, None


POOL = {}   # persistent envs (creating envs leaks ~2 MB each); a deal is replayed exactly with YCORE.set_duel_seed


def get_env(opp, seat, slot):
    lst = POOL.setdefault((opp, seat), [])
    d1, d2 = (a.focus_deck, opp) if seat == 0 else (opp, a.focus_deck)
    while len(lst) <= slot:
        lst.append(ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=1, num_threads=1, seed=len(lst) + 1, deck1=d1, deck2=d2,
                               max_options=128, n_history_actions=32, play_mode='self', async_reset=False, greedy_reward=False, timeout=600, oppo_info=False, player=-1))
    return lst[slot]


def fresh(seed, opp, seat, slot):
    e = get_env(opp, seat, slot); YCORE.set_duel_seed(int(seed)); o, inf = e.reset(); YCORE.set_duel_seed(-1)
    return e, o, inf


def stack(obs_list):
    return {k: torch.tensor(np.concatenate([ob[k] for ob in obs_list]), device=dev) for k in K}


def cat_mem(ms):   # list of ((c,h),(c,h)) per row -> batched pair
    return (tuple(torch.cat([m_[0][i] for m_ in ms]) for i in range(2)), tuple(torch.cat([m_[1][i] for m_ in ms]) for i in range(2)))


class Game:
    def __init__(self, idx, gid, m):
        self.idx = idx; self.seed = int(rng.integers(1, 2**31 - 1)); self.opp = opps[int(rng.integers(0, len(opps)))]
        self.dseat = int(gid % 2) if a.second else 0   # ROLAD's player index (0 = goes first); decides how the deal is set up
        self.oplan = a.opp_plan > 0 and float(rng.random()) < a.opp_plan
        if self.oplan: self.seat = 1 - self.dseat; self.target = 1   # planned side = the opponent, turn 1 (its combo, or its hand traps)
        else: self.seat = self.dseat; self.target = 1 if self.seat == 0 else 2
        self.env, self.obs, self.info = fresh(self.seed, self.opp, self.dseat, idx * (C + 1))
        self.prefix = []; self.rec = []; self.changed = 0; self.done = False
        z = lambda: torch.zeros(1, m.rnn_c, device=dev)
        self.mem = ((z(), z()), (z(), z()))
    @property
    def tp(self): return int(self.info['to_play'][0])
    @property
    def turn(self): return int(self.obs['global_'][0][4])
    def n_legal(self): return max(1, int((self.obs['actions_'][0][:, 3] != 0).sum()))
    def at_decision(self): return self.tp == self.seat and self.turn == self.target and self.n_legal() > 1
    def step(self, act, new_mem):
        self.obs, rr, te, tr, self.info = self.env.step(np.array([act], np.int32)); self.prefix.append(act); self.mem = new_mem
        if te[0] or tr[0] or self.turn > self.target: self.done = True


def forward(m, obs_list, mems, mains):
    with torch.no_grad():
        (n1, n2), lg, v, _ = m.step(stack(obs_list), *cat_mem(mems), torch.tensor(mains, device=dev), torch.zeros(len(obs_list), dtype=torch.bool, device=dev))
    split = [((n1[0][i:i + 1], n1[1][i:i + 1]), (n2[0][i:i + 1], n2[1][i:i + 1])) for i in range(len(obs_list))]
    return split, lg.cpu(), v.cpu()


def plan_round(m, games):
    """games all sit at a planned decision: evaluate every candidate of every game in one batched continuation."""
    split, lg, _ = forward(m, [g.obs for g in games], [g.mem for g in games], [True] * len(games))
    rows = []   # [game index, candidate, env, obs, info, mem, done, value]
    for gi, g in enumerate(games):
        nl = g.n_legal(); pri = torch.softmax(lg[gi, :nl], -1).numpy()
        cand = [int(x) for x in np.argsort(-pri)[:a.k]]
        rest = [x for x in range(nl) if x not in cand]
        if rest: cand += [int(x) for x in rng.choice(rest, size=min(a.extra, len(rest)), replace=False)]
        g.cand = cand; g.greedy = int(lg[gi].argmax()); g.new_mem = split[gi]
        for j, ca in enumerate(cand):
            e, o, inf = fresh(g.seed, g.opp, g.dseat, g.idx * (C + 1) + 1 + j)
            dn, val = False, 0.0
            for act in g.prefix + [ca]:
                tpb = int(inf['to_play'][0])
                o, r, te, tr, inf = e.step(np.array([act], np.int32))
                if te[0] or tr[0]:
                    dn, val = True, (1.0 if (r[0] > 0) == (tpb == g.seat) else -1.0); break
            rows.append([gi, ca, e, o, inf, split[gi], dn, val])
    for it in range(200):
        live = [r for r in rows if not r[6]]
        if not live: break
        tps = [int(r[4]['to_play'][0]) for r in live]
        spl, lgc, vc = forward(m, [r[3] for r in live], [r[5] for r in live], [tp == games[r[0]].seat for tp, r in zip(tps, live)])
        for i, r in enumerate(live):
            g = games[r[0]]
            if int(r[3]['global_'][0][4]) > g.target:   # the planned turn is over: judge with the model's own value, from ROLAD's side
                vv = float(vc[i, 0]); r[7] = vv if tps[i] == g.seat else -vv; r[6] = True; continue
            r[5] = spl[i]
            o, rw, te, tr, inf = r[2].step(lgc[i:i + 1].argmax(-1).numpy().astype(np.int32))
            if te[0] or tr[0]:
                r[7] = 1.0 if (rw[0] > 0) == (tps[i] == g.seat) else -1.0; r[6] = True
            r[3], r[4] = o, inf
    for gi, g in enumerate(games):
        vals = [r[7] for r in rows if r[0] == gi]
        best = g.cand[int(np.argmax(vals))]
        mem = torch.cat([g.mem[0][0], g.mem[0][1]], -1)[0].cpu().numpy()   # ROLAD is the 'main' player: its memory is r1
        g.rec.append(({k: g.obs[k][0].copy() for k in K}, mem, best))
        if best != g.greedy: g.changed += 1
        g.step(best, g.new_mem)


def traj_round(m, games):
    """whole-turn sampling: for each game, replay the deal into C+1 envs; try 0 plays the model's top move all turn, the others
    sample moves (as in training). Each try is judged by how the game ends (rest of the game: both sides top move) plus the model's
    own value at the end of the planned turn. The best try's moves become the training targets."""
    N = C + 1; tries_all = []
    for rnd in range(max(1, a.traj_rounds)):
        rows = []   # dict per try
        for gi, g in enumerate(games):
            for j in range(N):
                e, o, inf = fresh(g.seed, g.opp, g.dseat, g.idx * N + j)
                for act in g.prefix: o, _, _, _, inf = e.step(np.array([act], np.int32))
                rows.append(dict(gi=gi, j=rnd * N + j, e=e, o=o, inf=inf, mem=g.mem, rec=[], ch=0, done=False, phase=0, vend=0.0, out=0.0, n=0))
        _run_tries(m, games, rows)
        for r in rows: r.pop('e'); r.pop('o'); r.pop('inf'); r.pop('mem')
        tries_all += rows
    for gi, g in enumerate(games):
        tries = [r for r in tries_all if r['gi'] == gi]
        score = [(r['out'] if a.traj_playout else 0.0) + 0.5 * r['vend'] + 1e-6 * rng.random() for r in tries]
        b = tries[int(np.argmax(score))]
        g.rec = b['rec']; g.changed = b['ch']; g.traj_best_j = b['j']; g.traj_gain = max(score) - score[0]
        g.done = True


def _run_tries(m, games, rows):
    for it in range(1600):
        live = [r for r in rows if not r['done']]
        if not live: break
        tps = [int(r['inf']['to_play'][0]) for r in live]
        spl, lgc, vc = forward(m, [r['o'] for r in live], [r['mem'] for r in live], [tp == games[r['gi']].seat for tp, r in zip(tps, live)])
        for i, r in enumerate(live):
            g = games[r['gi']]; vv = float(vc[i, 0]); vv = vv if tps[i] == g.seat else -vv
            if r['phase'] == 0 and int(r['o']['global_'][0][4]) > g.target:   # planned turn over
                r['vend'] = vv; r['phase'] = 1
                if not a.traj_playout: r['done'] = True; continue
            if r['n'] > 1500: r['out'] = vv; r['done'] = True; continue   # very long game: fall back to the value
            nl = max(1, int((r['o']['actions_'][0][:, 3] != 0).sum())); act = int(lgc[i].argmax())
            if r['phase'] == 0 and tps[i] == g.seat:
                if r['j'] > 0 and nl > 1:
                    act = int(torch.distributions.Categorical(logits=lgc[i, :nl] / a.traj_temp).sample())
                if nl > 1:
                    r['rec'].append(({k: r['o'][k][0].copy() for k in K}, torch.cat([r['mem'][0][0], r['mem'][0][1]], -1)[0].cpu().numpy(), act))
                    if act != int(lgc[i].argmax()): r['ch'] += 1
            r['mem'] = spl[i]
            o, rw, te, tr, inf = r['e'].step(np.array([act], np.int32)); r['n'] += 1
            r['o'], r['inf'] = o, inf
            if te[0] or tr[0]:
                res = 1.0 if (rw[0] > 0) == (tps[i] == g.seat) else -1.0
                r['out'] = res
                if r['phase'] == 0: r['vend'] = res
                r['done'] = True


def advance(m, games):
    """play every game greedily until it reaches a planned decision or ends."""
    for it in range(1500):
        busy = [g for g in games if not g.done and not g.at_decision()]
        if not busy: return
        split, lg, _ = forward(m, [g.obs for g in busy], [g.mem for g in busy], [g.tp == g.seat for g in busy])
        for i, g in enumerate(busy):
            g.step(int(lg[i].argmax()), split[i])


nbatch = 0; traj_games = 0; traj_sampled_won = 0
restart_trainer_after_next_save()
m, mname = newest_model(); opp_dec = 0; games_done = 0; shard = []; t0 = time.time(); ch_tot = 0; dec_tot = 0; gid = 0; last_shard = 0; last_reload = 0
MY_MTIME = os.path.getmtime(os.path.abspath(__file__))
log(f'search worker started on {dev} with {mname} | k={a.k} extra={a.extra} parallel={a.parallel} | whole-turn tries every {a.traj_every} batches')
while games_done < a.max_games:
    if m is None:
        time.sleep(60); m, mname = newest_model(); continue
    try:
        batch = [Game(i, gid + i, m) for i in range(a.parallel)]; gid += a.parallel; nbatch += 1
        traj = a.traj_every > 0 and nbatch % a.traj_every == 0
        while True:
            advance(m, batch)
            at = [g for g in batch if not g.done and g.at_decision()]
            if not at: break
            if traj:
                traj_round(m, at); traj_games += len(at); traj_sampled_won += sum(g.traj_best_j > 0 for g in at)
            else:
                plan_round(m, at)
    except Exception as ex:
        log('batch failed:', repr(ex)[:300]); continue
    for g in batch:
        shard += g.rec; ch_tot += g.changed; dec_tot += len(g.rec); opp_dec += len(g.rec) if g.oplan else 0
    games_done += len(batch)
    if games_done - last_shard >= a.shard_games and shard:
        last_shard = games_done
        arr = {k: np.stack([r[0][k] for r in shard]) for k in K}
        name = os.path.join(out_dir, f'shard_{int(time.time() * 1000)}')
        np.savez_compressed(name + '.tmp', mem=np.stack([r[1] for r in shard]).astype(np.float32), act=np.array([r[2] for r in shard], np.int64), **arr)
        os.replace(name + '.tmp.npz', name + '.npz')
        for f in sorted(glob.glob(os.path.join(out_dir, 'shard_*.npz')))[:-a.keep_shards]:
            try: os.remove(f)
            except OSError: pass
        log(f'{games_done} games planned | {dec_tot} decisions, planning changed {100 * ch_tot / max(dec_tot, 1):.0f}%' + (f' ({opp_dec} for the opponents)' if a.opp_plan else '') + f' | whole-turn tries: a sampled try beat the top-move try in {traj_sampled_won}/{traj_games} | {(time.time() - t0) / games_done:.1f}s per game | model {mname}' + (f' | engine errors {YCORE.engine_errors()} (last: {YCORE.last_engine_error()})' if hasattr(YCORE, 'engine_errors') and YCORE.engine_errors() else ''))
        shard = []
    if os.path.getmtime(os.path.abspath(__file__)) != MY_MTIME:   # code updated: exit so the launcher restarts the new version
        log('search_worker.py changed on disk - restarting'); sys.exit(0)
    if games_done - last_reload >= a.reload_games:
        last_reload = games_done
        m2, n2_ = newest_model()
        if m2 is not None: m, mname = m2, n2_
