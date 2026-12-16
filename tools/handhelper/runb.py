# Batched turn-1 lines: B games in lockstep, one model forward per step for all of them.
# ROLAD (final-br) goes first with a forced opening hand; the opponent (o_typhoon) always takes its last option
# (cancel / No) = never interrupts. ROLAD plays the model's top move. Output: one JSON line per hand with the
# engine's own log lines (parsed later by parse.py).
# usage: runb.py MODEL HANDS.jsonl OUT.jsonl [B] [shard_index shard_count]   (env: PORT = folder with model.py, RUN = runtime run folder, TODO = optional file of hand indices)
# Resumable: hands already in OUT are skipped. Tested Dec 15 on 1037.1M: 96/96 hands ok, ~1-2 hands/s per process.
import os, sys, json, ctypes, numpy as np, torch
LIBC = ctypes.CDLL(None)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get('PORT', '/tmp/ygoai-br/repo/port'))
from model import RNNAgent
import ygoenv
from ygoenv.ygopro import ygopro_ygoenv as YCORE
from ygoai.utils import init_ygopro
MODEL, HANDS, OUT = map(os.path.abspath, sys.argv[1:4]); B = int(sys.argv[4]) if len(sys.argv) > 4 else 12
SHARD = (int(sys.argv[5]), int(sys.argv[6])) if len(sys.argv) > 6 else (0, 1)
RUN = os.environ.get('RUN', '/tmp/rtcur/run'); os.chdir(RUN)
init_ygopro('YGOPro-v1', 'english', RUN + '/decks', RUN + '/code_list_ours.txt')
torch.set_num_threads(1)
ck = torch.load(MODEL, map_location='cpu', weights_only=False)
m = RNNAgent(); m.load_state_dict(ck['model'] if 'model' in ck else ck, strict=False); m.eval()
done = set()
if os.path.exists(OUT):
    for l in open(OUT):
        try: done.add(json.loads(l)['i'])
        except Exception: pass
TODO = set(int(x) for x in open(os.environ['TODO']).read().split()) if os.environ.get('TODO') else None   # optional: only these hand indices
queue = [H for H in (json.loads(l) for l in open(HANDS)) if H['i'] % SHARD[1] == SHARD[0] and H['i'] not in done and (TODO is None or H['i'] in TODO)]
queue.reverse()
out = open(OUT, 'a')
CODES = [int(l.split()[0]) for l in open(RUN + '/code_list_ours.txt') if l.strip()]
deck = [int(x) for x in open(RUN + '/decks/final-br.ydk').read().split('#extra')[0].split() if x.isdigit()]
K = ('cards_', 'global_', 'actions_', 'h_actions_')
LOC = {2: 'hand', 3: 'mz', 4: 'sz'}
def snap(o):
    d = {}
    for r in o['cards_'][0]:
        cid = (int(r[0]) << 8) | int(r[1])
        if int(r[2]) in LOC and int(r[4]) == 0 and 0 < cid <= len(CODES) and not int(r[6]):
            d.setdefault(LOC[int(r[2])], []).append(CODES[cid - 1])
    return d
fd1 = os.dup(1)
class Slot: pass
S = []
for b in range(B):
    s = Slot(); s.env = ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=1, num_threads=1, seed=b + 1, deck1='final-br', deck2='o_typhoon',
        max_options=128, n_history_actions=32, play_mode='self', async_reset=False, greedy_reward=False, timeout=600, oppo_info=False, player=-1, verbose=True)
    s.H = None; s.path = f'/tmp/rb_{os.getpid()}_{b}.txt'; S.append(s)
# the engine prints through C stdio: empty that buffer too, or its text lands in another game's log (found Dec 15, smoke test)
def redirect(s):
    LIBC.fflush(None); sys.stdout.flush(); s.f.flush(); os.dup2(s.f.fileno(), 1)
def restore():
    LIBC.fflush(None); sys.stdout.flush(); os.dup2(fd1, 1)
def start(s):
    if not queue: s.H = None; return
    H = queue.pop(); rest = list(deck)
    for c in H['h']: rest.remove(c)
    s.H = H; s.f = open(s.path, 'w'); redirect(s)
    try:
        YCORE.set_forced_hand(0, list(H['h']) + rest); YCORE.set_duel_seed(int(H['s']))
        s.o, s.inf = s.env.reset(); YCORE.set_duel_seed(-1); YCORE.set_forced_hand(0, [])
    finally: restore()
    s.mem = ((torch.zeros(1, m.rnn_c), torch.zeros(1, m.rnn_c)), (torch.zeros(1, m.rnn_c), torch.zeros(1, m.rnn_c)))
    s.board = None; s.n0 = 0; s.steps = 0; s.ok = True
def finish(s):
    s.f.close()
    log = [l.rstrip('\n') for l in open(s.path, errors='replace') if l.startswith('0 ') or l.startswith('### P0') or l.startswith('Player 0 chose')]
    s.ok = s.ok and sum(l.startswith('### P0') for l in log) == s.n0 and not any('### P0' in l[1:] for l in log)   # log must hold exactly this game's decisions
    out.write(json.dumps(dict(i=s.H['i'], h=s.H['h'], s=s.H['s'], ok=s.ok, n=s.n0, board=s.board, log=log)) + '\n'); out.flush()
    start(s)
for s in S: start(s)
cat = lambda ms, i, j: torch.cat([x[i][j] for x in ms])
while True:
    act_ = [s for s in S if s.H is not None]
    if not act_: break
    ob = {k: torch.from_numpy(np.concatenate([s.o[k] for s in act_])) for k in K}
    ms = [s.mem for s in act_]
    mains = torch.tensor([int(s.inf['to_play'][0]) == 0 for s in act_])
    with torch.no_grad():
        (n1, n2), lg, v, _ = m.step(ob, (cat(ms, 0, 0), cat(ms, 0, 1)), (cat(ms, 1, 0), cat(ms, 1, 1)), mains, torch.zeros(len(act_), dtype=torch.bool))
    for i, s in enumerate(act_):
        s.mem = ((n1[0][i:i+1], n1[1][i:i+1]), (n2[0][i:i+1], n2[1][i:i+1]))
        tp = int(s.inf['to_play'][0]); nl = max(1, int((s.o['actions_'][0][:, 3] != 0).sum()))
        redirect(s)
        try:
            if tp == 0:
                a = int(lg[i, :nl].argmax()); s.board = snap(s.o); s.n0 += 1; print(f'### P0 {a}', flush=True)
            else: a = nl - 1
            s.o, r, te, tr, s.inf = s.env.step(np.array([a], np.int32)); s.steps += 1
        finally: restore()
        end = bool(te[0] or tr[0]) or int(s.o['global_'][0][4]) >= 2 or s.steps > 600
        if end:
            s.ok = not (te[0] or tr[0]) and s.steps <= 600; finish(s)
