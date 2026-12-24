# Self-search worker (expert iteration, AlphaZero-style; uses only the model's own policy and value).
# Loop: take the newest saved model -> deal games with ROLAD going first (its turn 1 is planned) or second (its turn 2 is
# planned) -> at each of those decisions try the model's top-k moves plus a few random ones, finish the turn with the
# model's own play, judge it with the model's own value, keep the best -> write (position, memory, chosen move) shards
# that train.py learns from (--bc-coef). Several games are planned in lockstep so the graphics card works in big batches.
# Dec 13/15: some hands are scored on real games instead (--real-every): each tested line is played to the end of the game on
# many deals the planned side cannot tell from the real one (--redeal), and a new line is re-checked on fresh deals (--confirm-games).
#   python search_worker.py --deck run/decks --code-list run/code_list_ours.txt --ckpt-dir ../checkpoints-gpu --focus-deck final-br
import argparse, os, sys, glob, time, json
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
# Dec 13 (Belal: "I want hands scored on real gameplay. Its guess means nothing"): real-game line tests. Every Nth whole-turn
# batch (default 2: 1 in 4 batches with --traj-every 2; measured ~15-20% of planning time) takes, for each deal, the top-move line plus a few other lines from its tries and
# plays each one to the end of the game several more times (the planned turn exactly as tried, then both sides pick moves at
# --real-temp so the games differ). The line that wins most is learned; the model's own guess is not used.
# Dec 17 (Belal: "Yes. Make those changes"): default 2 -> 1, so every whole-turn batch is a real-game batch (1 in 2 batches with
# --traj-every 2, was 1 in 4). Twice the confirmed better lines per round; whole-turn batches scored by the guess are gone.
p.add_argument('--real-every', type=int, default=1, help='every Nth whole-turn batch scores lines on real games (0 = off; 1 = all of them)')
p.add_argument('--real-lines', type=int, default=4, help='lines tested per deal: the top-move line + N-1 others')
p.add_argument('--real-games', type=int, default=12, help='extra games per line (the try\'s own game also counts)')
p.add_argument('--real-temp', type=float, default=0.5, help='move temperature for both sides after the planned turn in real games')
# Dec 19 (Belal: "lines should be tested against hard opponents only. either against hand traps, or opponents trying to break
# the board. that's the only thing that matters"): in real-game line tests the other side plays like the strong-test opponent.
# On the planned turn (its hand traps / responses) and on the turn after it (its own turn: breaking the board) it searches
# every decision with more than one option: top --hard-k moves + --hard-extra random ones, each finished to the end of that
# turn with top moves and judged by the model's value from its side; it plays the best. The planned side plays its top moves
# on those two turns (its board's own negates), so a line only wins by holding up. After that both sides play at --real-temp.
p.add_argument('--hard', type=int, default=1, help='1 = the other side searches its decisions in real-game line tests (hard opponent); 0 = old normal-strength opponent')
p.add_argument('--hand-trap', type=int, default=1, help='1 = every re-dealt test deal gives the other side at least one hand trap in its opening hand')
# Dec 19 evening: searching every decision (4 + 2 candidates) cut the planners' output about 100x (2 shards/hour, was ~280).
# Default now: search only the decisions that decide the game - a chain/"use this effect?" prompt where it can respond (its hand
# traps and quick effects) and its main-phase choices on its own turn (how it breaks the board) - with top 2 + 1 random moves.
# Card/zone/target picks while resolving use its top move. --hard-scope all = every decision, as before.
p.add_argument('--hard-scope', default='key', choices=['key', 'all'])
p.add_argument('--hard-k', type=int, default=2); p.add_argument('--hard-extra', type=int, default=1)
p.add_argument('--hard-slots', type=int, default=48, help='spare engines per opponent deck used by the hard opponent\'s search')
# Dec 15 (Belal: "The hand and deck order should be random every single time"): real-game replays no longer reuse the deal.
# Each replay game gets its own deal that the planned side cannot tell apart from the real one (its own hand, the board and
# everything it has seen stay the same; the other side's unseen hand cards, both decks' order and the engine's luck are new).
# The tested line is followed move for move while the game goes as it did; when it doesn't (a different response), the
# planned side plays on with its own moves. Lines are compared on the same set of deals.
p.add_argument('--redeal', type=int, default=1, help='1 = every real-game replay gets a new deal consistent with what the planned side has seen')
p.add_argument('--redeal-tries', type=int, default=16, help='deals tried per replay before falling back to keeping more of the real deal')
p.add_argument('--confirm-games', type=int, default=12, help='when another line beat the top-move line, both are played this many more games on new deals; the result is pooled and the gain on these games is the "confirmed gain" (0 = off)')
p.add_argument('--second', type=int, default=1, help='1 = alternate: ROLAD first (plan its turn 1) / ROLAD second (plan its turn 2)')
p.add_argument('--opp-plan', type=float, default=0.5, help='share of games that plan the opponent instead: its turn 1 when it goes first, '
               'its responses (hand traps) on ROLAD\'s turn 1 when it goes second - so the opponents learn to play like strong players')
# Dec 21 (Belal: "it needs to be able to think and understand. it needs to PLAY well"; chose whole-game thinking): the batches
# that were planned decision by decision on one turn now think on every decision of turns 1 to --whole-game, for BOTH sides
# (ROLAD and its opponent, going first and second): its top --wg-k moves + --wg-extra random ones are each played on to the end
# of the next turn (--wg-horizon 1: the other side gets its answer, so a move is judged by how it holds up, not by how it
# looks) with both sides' top moves, judged by the model's value from the mover's side (or the result if the game ends), and
# the best is played and learned. The whole-turn batches with real-game line tests vs the hard opponent stay as they were.
p.add_argument('--whole-game', type=int, default=4, help='think on every decision of turns 1..N for both sides in the decision-by-decision batches (0 = old: one planned turn, one side)')
p.add_argument('--wg-k', type=int, default=3); p.add_argument('--wg-extra', type=int, default=1)
# Dec 22 (Belal: "Raise it to about half"): whole-game batches took ~8% of planner time at 1 per line-test batch (a line-test
# batch takes ~11x longer). Now --wg-batches whole-game batches run per line-test batch, so each gets about half the time.
# Measured Dec 22 with 11: whole-game got 70% of the time (55-85% per machine), so 5 per line-test batch for about half.
p.add_argument('--wg-batches', type=int, default=5, help='whole-game batches per line-test batch (used when --whole-game > 0)')
p.add_argument('--wg-horizon', type=int, default=1, help='each candidate is played on to the end of this many turns after the current one (0 = end of the current turn)')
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


def get_env(opp, seat, slot, tag=''):
    lst = POOL.setdefault((opp, seat, tag), [])
    d1, d2 = (a.focus_deck, opp) if seat == 0 else (opp, a.focus_deck)
    while len(lst) <= slot:
        lst.append(ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=1, num_threads=1, seed=len(lst) + 1, deck1=d1, deck2=d2,
                               max_options=128, n_history_actions=32, play_mode='self', async_reset=False, greedy_reward=False, timeout=600, oppo_info=False, player=-1))
    return lst[slot]


def read_main(name):
    """main deck of run/decks/<name>.ydk, read exactly like the engine's read_decks (so forced orders match its cards)"""
    out = []
    with open(os.path.join(a.deck, name + '.ydk'), newline='') as f:
        for ln in f:
            ln = ln.rstrip('\n')
            if 'side' in ln or 'extra' in ln: break
            if ln and ln.isdigit(): out.append(int(ln))
    return out


MAIN = {d: read_main(d) for d in deck_names}
CID = {}
with open(a.code_list) as _f:
    for _i, _ln in enumerate(_f, 1):
        _p = _ln.split()
        if _p and _p[0].isdigit(): CID[int(_p[0])] = _i   # the engine's card id = line number in the code list
HAND_LOC, CANCEL = 2, 9   # location id of the hand; ActionAct::Cancel (pass / no)
# Dec 19 (Belal: "make every deal give at least one hand trap"): in real-game line tests the other side's re-dealt opening hand
# always holds at least one of these when its deck has one (Ash, Ghost Ogre, Droll, Veiler, Fuwalos, Impermanence, Dominus x3).
HAND_TRAPS = {14558127, 59438930, 94145021, 97268402, 42141493, 10045474, 40366667, 97045737, 6325660}
HTSTAT = [0, 0]   # test deals whose other side holds a hand trap in its opening hand, test deals


def fresh(world, opp, seat, slot, tag=''):
    """world = (player 0's deck order, player 1's deck order, duel seed); first card of an order is drawn first"""
    e = get_env(opp, seat, slot, tag)
    YCORE.set_forced_hand(0, [int(x) for x in world[0]]); YCORE.set_forced_hand(1, [int(x) for x in world[1]]); YCORE.set_duel_seed(int(world[2]))
    try:
        o, inf = e.reset()
    finally:
        YCORE.set_duel_seed(-1); YCORE.set_forced_hand(0, []); YCORE.set_forced_hand(1, [])
    return e, o, inf


def okey(o, act):
    """what an option does, independent of option order and deck order: its action features plus where its card is"""
    row = o['actions_'][0][act]; sp = int(row[0]); k = tuple(int(x) for x in row[1:12])
    if sp > 0:
        c = o['cards_'][0][sp - 1]; k += (int(c[2]), int(c[3]), int(c[4]), int(c[0]) * 256 + int(c[1]))   # location, zone, side, card
    return k


def opt_keys(o):
    nl = max(1, int((o['actions_'][0][:, 3] != 0).sum()))
    return [okey(o, i) for i in range(nl)]


def is_pass(k): return k[3] == CANCEL


def vhash(o):
    """fingerprint of what a side sees (options in a fixed order, as deck order can change their order)"""
    import hashlib
    h = hashlib.md5()
    for k in ('cards_', 'global_', 'h_actions_'): h.update(np.ascontiguousarray(o[k]).tobytes())
    for row in sorted(map(bytes, o['actions_'][0])): h.update(row)
    return h.digest()


def same_view(o, ref):
    """True when the planned side sees exactly the same thing (cards, game state, its own past moves, its options)"""
    for k in ('cards_', 'global_', 'h_actions_'):
        if not np.array_equal(o[k], ref[k]): return False
    ka, kb = o['actions_'][0], ref['actions_'][0]
    return sorted(map(bytes, ka)) == sorted(map(bytes, kb))


def _touched(g, side):
    """card ids of one side that the game before the decision depends on: cards it played or chose (from its own view)
    and its cards the planned side can see now. They keep their place in the deal."""
    t = set()
    for tp, k in g.pkeys:
        if len(k) == 15 and k[14] > 0:
            if tp == side and k[13] == 0: t.add(k[14])
            elif tp != side and k[13] == 1: t.add(k[14])
    rel = 0 if side == g.seat else 1   # side as seen in the planned side's view
    for c in g.ref['cards_'][0]:
        if int(c[2]) > 0 and int(c[4]) == rel and int(c[0]) * 256 + int(c[1]) > 0: t.add(int(c[0]) * 256 + int(c[1]))
    return t


def sample_world(g, att):
    """a deal the planned side cannot tell apart from the real one; every candidate is checked by replaying the game to
    the decision (replay_world). Tries in order:
    'full' (first 4): new engine luck; planned side keeps the cards it has drawn, the rest of its deck is reshuffled; the
          other side keeps the opening-hand cards it played or chose, the rest of its hand and its whole deck are re-dealt.
    'swap' (up to the last 2): same engine luck; every card that the game so far depends on (played, chosen, searched,
          seen) keeps its place, all the others (the other side's unused opening cards, both decks' unseen cards) are
          dealt among the remaining places at random - for turns after the opponent's combo, where draws and searches
          tie the deal down.
    'deck' (last 2): as 'swap' but the other side's opening hand stays. Then the real deal ('same')."""
    P = g.seat; Q = 1 - P; O = [list(g.world0[0]), list(g.world0[1])]
    T = a.redeal_tries; kP = 5 + (1 if (P == 1 and g.target == 2) else 0)
    if att >= T: return g.world0, 'same'
    level = 'full' if att < min(4, T - 2) else ('swap' if att < T - 2 else 'deck')
    if level == 'full':
        O[P] = O[P][:kP] + [O[P][kP + int(i)] for i in rng.permutation(len(O[P]) - kP)]
        used, took = {}, {}
        for tp, k in g.pkeys:   # the other side's moves before the decision: cards it played/chose from its hand, cards it took from its deck
            if tp == Q and len(k) == 15 and k[13] == 0 and k[14] > 0:
                if k[11] == HAND_LOC: used[k[14]] = used.get(k[14], 0) + 1
                elif k[11] == 1: took[k[14]] = took.get(k[14], 0) + 1
        keep, pool = [], list(O[Q][5:])
        for c in O[Q][:5]:
            if used.get(CID.get(c, -1), 0) > 0: used[CID[c]] -= 1; keep.append(c)
            else: pool.append(c)
        pool = [pool[int(i)] for i in rng.permutation(len(pool))]
        hand, deck = [], []
        for c in pool:   # fill the opening hand; cards the other side later took from its deck stay in the deck where possible
            if len(keep) + len(hand) < 5 and took.get(CID.get(c, -1), 0) <= 0: hand.append(c)
            else:
                if took.get(CID.get(c, -1), 0) > 0: took[CID[c]] -= 1
                deck.append(c)
        while len(keep) + len(hand) < 5: hand.append(deck.pop(0))
        if a.hand_trap and not any(c in HAND_TRAPS for c in keep + hand) and hand:
            ht = [i for i, c in enumerate(deck) if c in HAND_TRAPS]
            if ht:   # swap a random hand trap from the deck with a random re-dealt hand card (the replay still checks the deal)
                i = ht[int(rng.integers(0, len(ht)))]; j = int(rng.integers(0, len(hand)))
                hand[j], deck[i] = deck[i], hand[j]
        O[Q] = keep + hand + deck
        return (O[0], O[1], int(rng.integers(1, 2**31 - 1))), level
    for side, start in ((P, kP), (Q, 5 if level == 'deck' else 0)):
        t = _touched(g, side)
        free = [i for i in range(start, len(O[side])) if CID.get(O[side][i], -1) not in t]
        cards = [O[side][i] for i in free]
        for i, j in zip(free, rng.permutation(len(free))): O[side][i] = cards[int(j)]
    return (O[0], O[1], g.world0[2]), level


def replay_world(e, o, inf, g, hist=None):
    """replay the game up to the planned decision on a new deal, move for move by what each move does. A new prompt for
    the other side (a card it now holds could respond) is passed, so what the planned side saw stays true; a recorded pass
    of the other side that is not asked this time is skipped. Returns (obs, info, the other side's observations, ok)."""
    P = g.seat; Q = 1 - P; keys = g.pkeys; i = 0; qobs = []
    for _ in range(3 * len(keys) + 60):
        tp = int(inf['to_play'][0])
        if i >= len(keys) and tp == P: break
        opts = opt_keys(o); j = None
        if i < len(keys) and tp == keys[i][0]:
            if tp == P and g.phash.get(i) is not None and vhash(o) != g.phash[i]: return o, inf, qobs, False   # the planned side would have seen something else
            if keys[i][1] in opts: j = opts.index(keys[i][1]); i += 1
            elif tp == Q and is_pass(keys[i][1]): i += 1; continue   # the other side is not asked this time
            else: return o, inf, qobs, False
        elif tp == Q:
            j = next((x for x, k in enumerate(opts) if is_pass(k)), None)
            if j is None: return o, inf, qobs, False
        elif i < len(keys) and keys[i][0] == Q and is_pass(keys[i][1]):
            i += 1; continue
        else:
            return o, inf, qobs, False
        if tp == Q: qobs.append({k: o[k].copy() for k in K})
        if hist is not None: hist.append(j)
        o, _, te, tr, inf = e.step(np.array([j], np.int32))
        if te[0] or tr[0]: return o, inf, qobs, False
    else:
        return o, inf, qobs, False
    ok = int(inf['to_play'][0]) == P and int(o['global_'][0][4]) == g.target and same_view(o, g.ref)
    return o, inf, qobs, ok


def other_memory(m, seqs):
    """the other side's memory after its own observations (its memory never sees the planned side's), one per sequence"""
    n = len(seqs); H = m.rnn_c; z1 = torch.zeros(1, H, device=dev)
    c2 = torch.zeros(n, H, device=dev); h2 = torch.zeros(n, H, device=dev)
    for t in range(max([len(s) for s in seqs] + [0])):
        idx = [i for i in range(n) if t < len(seqs[i])]
        b = len(idx); ix = torch.tensor(idx, device=dev)
        with torch.no_grad():
            (_, n2), _, _, _ = m.step(stack([seqs[i][t] for i in idx]), (z1.expand(b, H), z1.expand(b, H)), (c2[ix], h2[ix]),
                                      torch.zeros(b, dtype=torch.bool, device=dev), torch.zeros(b, dtype=torch.bool, device=dev))
        c2[ix] = n2[0]; h2[ix] = n2[1]
    return [(c2[i:i + 1], h2[i:i + 1]) for i in range(n)]


def stack(obs_list):
    return {k: torch.tensor(np.concatenate([ob[k] for ob in obs_list]), device=dev) for k in K}


def cat_mem(ms):   # list of ((c,h),(c,h)) per row -> batched pair
    return (tuple(torch.cat([m_[0][i] for m_ in ms]) for i in range(2)), tuple(torch.cat([m_[1][i] for m_ in ms]) for i in range(2)))


class Game:
    def __init__(self, idx, gid, m, wg=False):
        self.idx = idx; self.seed = int(rng.integers(1, 2**31 - 1)); self.opp = opps[int(rng.integers(0, len(opps)))]
        self.dseat = int(gid % 2) if a.second else 0   # ROLAD's player index (0 = goes first); decides how the deal is set up
        self.wg = wg; self.wg_n = [0, 0]   # whole-game thinking: decisions by ROLAD, by the opponent
        self.oplan = (not wg) and a.opp_plan > 0 and float(rng.random()) < a.opp_plan
        if wg: self.seat = self.dseat; self.target = a.whole_game   # every decision of turns 1..N, both sides (memory slot 0 = ROLAD)
        elif self.oplan: self.seat = 1 - self.dseat; self.target = 1   # planned side = the opponent, turn 1 (its combo, or its hand traps)
        else: self.seat = self.dseat; self.target = 1 if self.seat == 0 else 2
        d0, d1 = (a.focus_deck, self.opp) if self.dseat == 0 else (self.opp, a.focus_deck)   # player 0 goes first
        self.world0 = ([MAIN[d0][int(i)] for i in rng.permutation(len(MAIN[d0]))], [MAIN[d1][int(i)] for i in rng.permutation(len(MAIN[d1]))], self.seed)
        self.env, self.obs, self.info = fresh(self.world0, self.opp, self.dseat, idx * (C + 1))
        self.prefix = []; self.pkeys = []; self.phash = {}; self.rec = []; self.changed = 0; self.done = False; self.real = None
        z = lambda: torch.zeros(1, m.rnn_c, device=dev)
        self.mem = ((z(), z()), (z(), z()))
    @property
    def tp(self): return int(self.info['to_play'][0])
    @property
    def turn(self): return int(self.obs['global_'][0][4])
    def n_legal(self): return max(1, int((self.obs['actions_'][0][:, 3] != 0).sum()))
    def at_decision(self):
        if self.wg: return self.turn <= self.target and self.n_legal() > 1
        return self.tp == self.seat and self.turn == self.target and self.n_legal() > 1
    def step(self, act, new_mem):
        if self.tp == self.seat: self.phash[len(self.pkeys)] = vhash(self.obs)   # what the planned side saw at each of its moves
        self.pkeys.append((self.tp, okey(self.obs, act)))
        self.obs, rr, te, tr, self.info = self.env.step(np.array([act], np.int32)); self.prefix.append(act); self.mem = new_mem
        if te[0] or tr[0] or self.turn > self.target: self.done = True


def forward(m, obs_list, mems, mains):
    with torch.no_grad():
        (n1, n2), lg, v, _ = m.step(stack(obs_list), *cat_mem(mems), torch.tensor(mains, device=dev), torch.zeros(len(obs_list), dtype=torch.bool, device=dev))
    split = [((n1[0][i:i + 1], n1[1][i:i + 1]), (n2[0][i:i + 1], n2[1][i:i + 1])) for i in range(len(obs_list))]
    return split, lg.cpu(), v.cpu()


def plan_round(m, games):
    """games all sit at a planned decision: evaluate every candidate of every game in one batched continuation."""
    global wg_sec
    t_w = time.time()
    split, lg, _ = forward(m, [g.obs for g in games], [g.mem for g in games], [g.tp == g.seat for g in games])
    rows = []   # [game index, candidate, env, obs, info, mem, done, value]
    for gi, g in enumerate(games):
        g.sd = g.tp; g.tend = g.turn + a.wg_horizon if g.wg else g.target   # who decides (value from its side); candidates are judged after turn tend
        kk, ex = (a.wg_k, a.wg_extra) if g.wg else (a.k, a.extra)
        nl = g.n_legal(); pri = torch.softmax(lg[gi, :nl], -1).numpy()
        cand = [int(x) for x in np.argsort(-pri)[:kk]]
        rest = [x for x in range(nl) if x not in cand]
        if rest: cand += [int(x) for x in rng.choice(rest, size=min(ex, len(rest)), replace=False)]
        g.cand = cand; g.greedy = int(lg[gi, :nl].argmax()); g.new_mem = split[gi]
        for j, ca in enumerate(cand):
            e, o, inf = fresh(g.world0, g.opp, g.dseat, g.idx * (C + 1) + 1 + j)
            dn, val = False, 0.0
            for act in g.prefix + [ca]:
                tpb = int(inf['to_play'][0])
                o, r, te, tr, inf = e.step(np.array([act], np.int32))
                if te[0] or tr[0]:
                    dn, val = True, (0.0 if r[0] == 0 else (1.0 if (r[0] > 0) == (tpb == g.sd) else -1.0)); break
            rows.append([gi, ca, e, o, inf, split[gi], dn, val])
    for it in range(200):
        live = [r for r in rows if not r[6]]
        if not live: break
        tps = [int(r[4]['to_play'][0]) for r in live]
        spl, lgc, vc = forward(m, [r[3] for r in live], [r[5] for r in live], [tp == games[r[0]].seat for tp, r in zip(tps, live)])
        for i, r in enumerate(live):
            g = games[r[0]]
            if int(r[3]['global_'][0][4]) > g.tend:   # the look-ahead is over: judge with the model's own value, from the deciding side
                vv = float(vc[i, 0]); r[7] = vv if tps[i] == g.sd else -vv; r[6] = True; continue
            r[5] = spl[i]
            nl = max(1, int((r[3]['actions_'][0][:, 3] != 0).sum()))
            o, rw, te, tr, inf = r[2].step(np.array([int(lgc[i, :nl].argmax())], np.int32))
            if te[0] or tr[0]:
                r[7] = 0.0 if rw[0] == 0 else (1.0 if (rw[0] > 0) == (tps[i] == g.sd) else -1.0); r[6] = True
            r[3], r[4] = o, inf
    for gi, g in enumerate(games):
        vals = [r[7] for r in rows if r[0] == gi]
        best = g.cand[int(np.argmax([v + 1e-6 * rng.random() for v in vals]))]
        own = g.mem[0] if g.sd == g.seat else g.mem[1]   # the deciding side's own memory (the planned side is the 'main' player: r1)
        mem = torch.cat([own[0], own[1]], -1)[0].cpu().numpy()
        g.rec.append(({k: g.obs[k][0].copy() for k in K}, mem, best))
        if best != g.greedy: g.changed += 1
        if g.wg:
            g.wg_n[g.sd != g.dseat] += 1; WG['dec'] += 1; WG['changed'] += best != g.greedy
            WG['turn'][min(g.turn, a.whole_game) - 1] += 1
        g.step(best, g.new_mem)
    if any(g.wg for g in games): wg_sec += time.time() - t_w


def traj_round(m, games, real=False):
    """whole-turn sampling: for each game, replay the deal into C+1 envs; try 0 plays the model's top move all turn, the others
    sample moves (as in training). Each try is judged by how the game ends (rest of the game: both sides top move) plus the model's
    own value at the end of the planned turn. The best try's moves become the training targets. real=True: lines are judged
    on real games only (_real_games)."""
    N = C + 1; tries_all = []
    for g in games: g.ref = {k: g.obs[k].copy() for k in K}   # what the planned side sees at the decision (new deals must match it)
    for rnd in range(max(1, a.traj_rounds)):
        rows = []   # dict per try
        for gi, g in enumerate(games):
            for j in range(N):
                e, o, inf = fresh(g.world0, g.opp, g.dseat, g.idx * N + j)
                for act in g.prefix: o, _, _, _, inf = e.step(np.array([act], np.int32))
                rows.append(dict(gi=gi, j=rnd * N + j, e=e, o=o, inf=inf, mem=g.mem, rec=[], ch=0, done=False, phase=0, vend=0.0, out=0.0, n=0,
                                 acts=[], keys=[], real_end=False, end0=False))
        _run_tries(m, games, rows)
        for r in rows: r.pop('e'); r.pop('o'); r.pop('inf'); r.pop('mem')
        tries_all += rows
    global real_sec
    t_r = time.time(); tested = _real_games(m, games, tries_all) if real and a.traj_playout else {}; real_sec += time.time() - t_r
    for gi, g in enumerate(games):
        if gi in tested:
            b, g.real = tested[gi]
            g.rec = b['rec']; g.changed = b['ch']; g.traj_best_j = b['j']; g.done = True; continue
        tries = [r for r in tries_all if r['gi'] == gi]
        score = [(r['out'] if a.traj_playout else 0.0) + 0.5 * r['vend'] + 1e-6 * rng.random() for r in tries]
        b = tries[int(np.argmax(score))]
        g.rec = b['rec']; g.changed = b['ch']; g.traj_best_j = b['j']; g.traj_gain = max(score) - score[0]
        g.done = True


def _real_games(m, games, tries_all):
    """Dec 13 (Belal: score lines on real games, not on the model's guess) + Dec 15 (new deal every game). Per deal: the
    top-move line (try 0) plus up to real_lines-1 other distinct lines from the tries (lines that won their own game first,
    otherwise picked at random). Every line is played on the same real_games+1 new deals (sample_world: the planned side
    cannot tell them from the real one). The planned turn follows the line while the game goes as it did, then both sides
    play on (planned turn: top moves; after it: moves picked at real_temp). The line with the most wins is learned (ties:
    random). If that is not the top-move line, both are played confirm_games more on new deals: the pooled result decides,
    and the gain on those fresh games is the confirmed gain (how much better the learned line really is)."""
    N = C + 1; pick = {}; G = a.real_games + 1
    for gi, g in enumerate(games):
        tries = [r for r in tries_all if r['gi'] == gi]
        habit = next(r for r in tries if r['j'] == 0)
        shuffled = [tries[int(x)] for x in rng.permutation(len(tries))]
        shuffled.sort(key=lambda r: 0 if (r['real_end'] and r['out'] > 0) else 1)   # winners of their own game first, random within
        seen = {tuple(habit['keys'])}; lines = [habit]
        for r in shuffled:
            if len(lines) >= a.real_lines: break
            key = tuple(r['keys'])
            if key not in seen: seen.add(key); lines.append(r)
        if len(lines) < 2: continue   # every try played the same line: nothing to compare
        pick[gi] = (lines, [[] for _ in lines])
    if not pick: return {}
    DEV.clear()
    stat = {gi: dict(full=0, swap=0, deck=0, same=0, games=0, followed=0, bad=0) for gi in pick}
    worlds = make_worlds(m, games, list(pick), G, stat)
    play_lines(m, games, worlds, [(gi, li, w) for gi in pick for w in range(G) for li in range(len(pick[gi][0]))],
               lambda gi, li: pick[gi][0][li]['keys'], lambda gi, li, x: pick[gi][1][li].append(x), stat)
    best = {}
    for gi, (lines, res) in pick.items():
        best[gi] = int(np.argmax([sum(x) + 1e-6 * rng.random() for x in res]))
    conf = {gi: bi for gi, bi in best.items() if bi > 0 and sum(pick[gi][1][bi]) > sum(pick[gi][1][0]) and a.confirm_games > 0}
    cres = {gi: ([], []) for gi in conf}
    if conf:
        cw = make_worlds(m, games, list(conf), a.confirm_games, stat)
        play_lines(m, games, cw, [(gi, x, w) for gi in conf for w in range(a.confirm_games) for x in (0, 1)],
                   lambda gi, x: pick[gi][0][conf[gi] if x else 0]['keys'], lambda gi, x, v: cres[gi][x].append(v), stat)
    wins = lambda x: (sum(1 for y in x if y > 0), len(x))
    out = {}
    for gi, (lines, res) in pick.items():
        bi = best[gi]; first = bi
        info = dict(new=bi > 0 and sum(res[bi]) > sum(res[0]), tie=bi > 0 and sum(res[bi]) == sum(res[0]), habit=wins(res[0]),
                    learned=wins(res[bi]), lines=len(lines), conf=None, **{k: stat[gi][k] for k in ('full', 'swap', 'deck', 'same', 'games', 'followed', 'bad')})
        if gi in conf:
            h, l = cres[gi]
            if h and l:
                hw, lw = wins(h), wins(l)
                info['conf'] = (lw[0] / lw[1] - hw[0] / hw[1], lw[0] / lw[1] > hw[0] / hw[1], hw, lw)
                if sum(res[0]) + sum(h) + 1e-6 * rng.random() > sum(res[bi]) + sum(l) + 1e-6 * rng.random(): bi = 0   # fresh games say: keep the top-move line
        info['kept_new'] = bi > 0
        if os.environ.get('SW_DEBUG'):
            log('real games deal', gi, 'lines (try, results):', [(l_['j'], ''.join('W' if x > 0 else ('L' if x < 0 else 'D') for x in rr)) for l_, rr in zip(lines, res)],
                'confirm', info['conf'], 'learned line', lines[bi]['j'], 'deals', {k: stat[gi][k] for k in ('full', 'swap', 'deck', 'same')}, 'followed', stat[gi]['followed'], '/', stat[gi]['games'], 'line ends:', DEV)
        if os.environ.get('SW_CONFIRM_OUT'):
            with open(os.environ['SW_CONFIRM_OUT'], 'a') as f:
                f.write(json.dumps(dict(opp=games[gi].opp, oplan=bool(games[gi].oplan), target=games[gi].target, res=[[float(x) for x in rr] for rr in res], first=first,
                                        conf=[[float(x) for x in c] for c in cres[gi]] if gi in cres else None, final=bi, **{k: stat[gi][k] for k in ('full', 'swap', 'deck', 'same', 'games', 'followed', 'bad')})) + '\n')
        out[gi] = (lines[bi], info)
    return out


def make_worlds(m, games, gis, n, stat):
    """n accepted deals per game (see sample_world / replay_world) plus the other side's memory on each"""
    N = C + 1; W = {}; seqs = []; where = []
    for gi in gis:
        g = games[gi]; W[gi] = []
        for w in range(n):
            if not a.redeal:
                W[gi].append([g.world0, 'same', None]); stat[gi]['same'] += 1; continue
            for att in range(a.redeal_tries + 1):
                world, level = sample_world(g, att)
                e, o, inf = fresh(world, g.opp, g.dseat, g.idx * N)
                o, inf, qobs, ok = replay_world(e, o, inf, g)
                if ok or level == 'same': break
            if not ok: stat[gi]['bad'] += 1   # even the real deal did not replay (should not happen): its games are not counted
            W[gi].append([world, level if ok else 'fail', None]); stat[gi][level if ok else 'same'] += ok
            if ok and level != 'same': seqs.append(qobs); where.append((gi, w))
    if seqs:
        for (gi, w), mem2 in zip(where, other_memory(m, seqs)): W[gi][w][2] = mem2
    return W


def play_lines(m, games, worlds, jobs, line_of, sink, stat):
    """play each (game, line, deal) job to the end; waves of at most N games per deal reuse the deal's N envs"""
    N = C + 1
    jobs = [jb for jb in jobs if worlds[jb[0]][jb[2]][1] != 'fail']
    while jobs:
        wave, rest, used = [], [], {}
        for jb in jobs:
            if used.get(jb[0], 0) < N: wave.append(jb); used[jb[0]] = used.get(jb[0], 0) + 1
            else: rest.append(jb)
        jobs = rest; rows = []; slot = {}
        for gi, li, w in wave:
            g = games[gi]; s = slot.get(gi, 0); slot[gi] = s + 1
            world, level, mem2 = worlds[gi][w]
            e, o, inf = fresh(world, g.opp, g.dseat, g.idx * N + s); hist = []
            if level == 'same' and world is g.world0 and not a.redeal:
                for act in g.prefix: o, _, _, _, inf = e.step(np.array([act], np.int32))
                hist = list(g.prefix); ok = True
            else:
                o, inf, _, ok = replay_world(e, o, inf, g, hist)
            if not ok: stat[gi]['bad'] += 1; continue
            HTSTAT[0] += any(c in HAND_TRAPS for c in world[1 - g.seat][:5]); HTSTAT[1] += 1
            mem = g.mem if mem2 is None else (g.mem[0], mem2)
            rows.append(dict(gi=gi, li=li, e=e, o=o, inf=inf, mem=mem, line=[k for tp, k in line_of(gi, li) if tp == g.seat], ptr=0, on=True, extra=0, n=0, done=False, res=None, world=world, hist=hist))
        _run_real(m, games, rows)
        for r in rows:
            if r['res'] is None: stat[r['gi']]['bad'] += 1
            else:
                sink(r['gi'], r['li'], r['res']); stat[r['gi']]['games'] += 1; stat[r['gi']]['followed'] += r['ptr'] >= len(r['line'])


DEV = {}


def _dev(r, why):
    r['on'] = False
    if os.environ.get('SW_DEBUG'):
        DEV[why] = DEV.get(why, 0) + 1
        if os.environ.get('SW_DEBUG') == '2': log('line ends at move', r['ptr'], 'of', len(r['line']), ':', why, '| next in line:', r['line'][r['ptr']] if r['ptr'] < len(r['line']) else None)


RESPOND = (2, 6)   # message ids: chain prompt, "use this effect?" prompt
MAIN_MSG = (1, 8)  # main phase / battle phase command


def _follow(r, g, o, pol):
    """a planned-side decision in the planned turn. The line is the planned side's own moves in order (the other side's
    moves are not part of it: it plays its own, from its own hand). Next move of the line available -> play it. Not
    available: a "respond?" prompt the line did not have -> pass; a card/zone/yes-no choice the line did not have -> the
    side's top move (a detail of resolving something); a main-phase choice -> jump to one of the next 3 moves of the line
    if one is available, else the line ends and the side plays on with its top moves."""
    line = r['line']; p_ = r['ptr']
    if p_ >= len(line): _dev(r, 'line over, planned side asked again'); return pol
    opts = opt_keys(o)
    if line[p_] in opts: r['ptr'] += 1; return opts.index(line[p_])
    msg = opts[0][2]; r['extra'] += 1
    if r['extra'] > 12: _dev(r, 'too many choices the line did not have'); return pol
    if msg in RESPOND:
        j = next((x for x, k in enumerate(opts) if is_pass(k)), None)
        if j is not None: return j
        _dev(r, 'forced response the line did not have'); return pol
    if msg not in MAIN_MSG: return pol
    for q in range(p_ + 1, min(p_ + 4, len(line))):
        if line[q] in opts and line[q][2] in MAIN_MSG: r['ptr'] = q + 1; return opts.index(line[q])
    _dev(r, 'next main-phase move of the line not available'); return pol


HARD = dict(dec=0, changed=0, bad=0, sec=0.0)   # hard-opponent search: decisions searched, moves changed from its top move, replays that failed


def _hard_turn(g, o):
    return a.hard and g.target <= int(o['global_'][0][4]) <= g.target + 1


def _hard_key(o):
    """a decision the hard opponent searches: with --hard-scope key only a respond prompt with something to respond with, or a main-phase choice"""
    if a.hard_scope == 'all': return True
    ks = opt_keys(o); msg = ks[0][2]
    if msg in RESPOND: return any(not is_pass(k) for k in ks)
    return msg in MAIN_MSG


def _hard_moves(m, games, need):
    """the other side's move at each decision in need = [(row, logits, memory after this decision, side to move)]: best of the
    top hard_k + hard_extra random candidates, each finished to the end of the turn with top moves and judged by the model's
    value from that side (or the result, if the game ends). Each candidate replays the row's game from its deal in a spare
    engine. Returns one move per entry (its top move if the replay did not reproduce the position)."""
    t_h = time.time(); pairs = []; best = []
    for ni, (r, lg, mem, tp) in enumerate(need):
        nl = max(1, int((r['o']['actions_'][0][:, 3] != 0).sum()))
        pri = torch.softmax(lg[:nl].float(), -1).numpy(); cand = [int(x) for x in np.argsort(-pri)[:a.hard_k]]
        rest = [x for x in range(nl) if x not in cand]
        if rest: cand += [int(x) for x in rng.choice(rest, size=min(a.hard_extra, len(rest)), replace=False)]
        best.append([cand[0], -9.0, False]); pairs += [(ni, c) for c in cand]
    for c0 in range(0, len(pairs), a.hard_slots):
        rows2 = []
        for s, (ni, ca) in enumerate(pairs[c0:c0 + a.hard_slots]):
            r, _, mem, tp = need[ni]; g = games[r['gi']]
            e, o, inf = fresh(r['world'], g.opp, g.dseat, s, 'S'); ok = True
            for act in r['hist']:
                o, _, te, tr, inf = e.step(np.array([act], np.int32))
                if te[0] or tr[0]: ok = False; break
            if not ok or int(inf['to_play'][0]) != tp or vhash(o) != vhash(r['o']): best[ni][2] = True; continue   # not the same position
            x = dict(ni=ni, ca=ca, e=e, mem=mem, sd=tp, t0=int(o['global_'][0][4]), done=False, val=0.0)
            o, rw, te, tr, inf = e.step(np.array([ca], np.int32))
            if te[0] or tr[0]: x['done'] = True; x['val'] = 0.0 if rw[0] == 0 else (1.0 if rw[0] > 0 else -1.0)
            x['o'], x['inf'] = o, inf; rows2.append(x)
        for _ in range(400):
            live = [x for x in rows2 if not x['done']]
            if not live: break
            tps = [int(x['inf']['to_play'][0]) for x in live]
            spl, lgc, vc = forward(m, [x['o'] for x in live], [x['mem'] for x in live], [t == games[need[x['ni']][0]['gi']].seat for t, x in zip(tps, live)])
            for i, x in enumerate(live):
                if int(x['o']['global_'][0][4]) > x['t0']: vv = float(vc[i, 0]); x['val'] = vv if tps[i] == x['sd'] else -vv; x['done'] = True; continue
                x['mem'] = spl[i]
                nl = max(1, int((x['o']['actions_'][0][:, 3] != 0).sum()))
                o, rw, te, tr, inf = x['e'].step(np.array([int(lgc[i, :nl].argmax())], np.int32))
                if te[0] or tr[0]: x['val'] = 0.0 if rw[0] == 0 else (1.0 if (rw[0] > 0) == (tps[i] == x['sd']) else -1.0); x['done'] = True
                x['o'], x['inf'] = o, inf
        for x in rows2:
            b = best[x['ni']]
            if not b[2] and x['val'] + 1e-6 * rng.random() > b[1]: b[0], b[1] = x['ca'], x['val']
    out = []
    for (r, lg, mem, tp), (ca, v, bad) in zip(need, best):
        nl = max(1, int((r['o']['actions_'][0][:, 3] != 0).sum())); top = int(lg[:nl].argmax())
        if bad: HARD['bad'] += 1; out.append(top); continue
        HARD['dec'] += 1; HARD['changed'] += ca != top; out.append(ca)
    HARD['sec'] += time.time() - t_h
    return out


def _run_real(m, games, rows):
    for it in range(3200):
        live = [r for r in rows if not r['done']]
        if not live: break
        tps = [int(r['inf']['to_play'][0]) for r in live]
        spl, lgc, _ = forward(m, [r['o'] for r in live], [r['mem'] for r in live], [tp == games[r['gi']].seat for tp, r in zip(tps, live)])
        acts = [None] * len(live); need = []; need_i = []
        for i, r in enumerate(live):
            g = games[r['gi']]
            if r['n'] > 1500: r['res'] = 0.0; r['done'] = True; continue   # very long game: a draw (no guessing)
            nl = max(1, int((r['o']['actions_'][0][:, 3] != 0).sum()))
            if int(r['o']['global_'][0][4]) <= g.target:   # the planned turn: the planned side's line, top moves otherwise
                act = int(lgc[i, :nl].argmax())
                if r['on'] and tps[i] == g.seat: act = _follow(r, g, r['o'], act)
            elif _hard_turn(g, r['o']):   # hard opponent: the turn after the planned one is played at full strength by both sides
                act = int(lgc[i, :nl].argmax())
            else:
                act = int(torch.distributions.Categorical(logits=lgc[i, :nl] / a.real_temp).sample()) if (nl > 1 and a.real_temp > 0) else int(lgc[i, :nl].argmax())
            if tps[i] != g.seat and nl > 1 and _hard_turn(g, r['o']) and _hard_key(r['o']):   # the other side searches its move (hand traps, breaking the board)
                need.append((r, lgc[i], spl[i], tps[i])); need_i.append(i)
            acts[i] = act
        if need:
            for i, act in zip(need_i, _hard_moves(m, games, need)): acts[i] = act
        for i, r in enumerate(live):
            if r['done']: continue
            g = games[r['gi']]; act = acts[i]
            r['mem'] = spl[i]; r['hist'].append(act)
            o, rw, te, tr, inf = r['e'].step(np.array([act], np.int32)); r['n'] += 1
            r['o'], r['inf'] = o, inf
            if te[0] or tr[0]:
                r['res'] = 0.0 if rw[0] == 0 else (1.0 if (rw[0] > 0) == (tps[i] == g.seat) else -1.0); r['done'] = True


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
            if r['phase'] == 0: r['acts'].append(act); r['keys'].append((tps[i], okey(r['o'], act)))   # the whole planned turn (both sides)
            r['mem'] = spl[i]
            o, rw, te, tr, inf = r['e'].step(np.array([act], np.int32)); r['n'] += 1
            r['o'], r['inf'] = o, inf
            if te[0] or tr[0]:
                res = 1.0 if (rw[0] > 0) == (tps[i] == g.seat) else -1.0
                r['out'] = res; r['real_end'] = True
                if r['phase'] == 0: r['vend'] = res; r['end0'] = True
                r['done'] = True


def advance(m, games):
    """play every game greedily until it reaches a planned decision or ends."""
    for it in range(1500):
        busy = [g for g in games if not g.done and not g.at_decision()]
        if not busy: return
        split, lg, _ = forward(m, [g.obs for g in busy], [g.mem for g in busy], [g.tp == g.seat for g in busy])
        for i, g in enumerate(busy):
            g.step(int(lg[i].argmax()), split[i])


WG = dict(dec=0, changed=0, turn=[0] * max(1, a.whole_game)); wg_sec = 0.0; wg_games = 0
real_st = dict(full=0, swap=0, deck=0, same=0, games=0, followed=0); real_cn = 0; real_cg = 0.0; real_ch = 0
nbatch = 0; traj_games = 0; traj_sampled_won = 0; real_n = 0; real_new = 0; real_hw = [0, 0]; real_lw = [0, 0]; real_bad = 0; real_sec = 0.0; real_tie = 0
restart_trainer_after_next_save()
m, mname = newest_model(); opp_dec = 0; games_done = 0; shard = []; t0 = time.time(); ch_tot = 0; dec_tot = 0; gid = 0; last_shard = 0; last_reload = 0
MY_MTIME = os.path.getmtime(os.path.abspath(__file__))
log(f'search worker started on {dev} with {mname} | k={a.k} extra={a.extra} parallel={a.parallel} | whole-turn tries every {a.traj_every} batches')
while games_done < a.max_games:
    if m is None:
        time.sleep(60); m, mname = newest_model(); continue
    try:
        traj = a.traj_every > 0 and (nbatch + 1) % ((a.wg_batches + 1) if a.whole_game > 0 else a.traj_every) == 0
        batch = [Game(i, gid + i, m, wg=a.whole_game > 0 and not traj) for i in range(a.parallel)]; gid += a.parallel; nbatch += 1
        real = traj and a.real_every > 0 and (nbatch // ((a.wg_batches + 1) if a.whole_game > 0 else a.traj_every)) % a.real_every == 0
        while True:
            advance(m, batch)
            at = [g for g in batch if not g.done and g.at_decision()]
            if not at: break
            if traj:
                traj_round(m, at, real)
                for g in at:
                    if g.real:   # real-game hands are counted on their own, so the planner measure keeps its meaning
                        real_n += 1; real_new += g.real['new']; real_tie += g.real['tie']; real_bad += g.real['bad']
                        for k_ in ('full', 'swap', 'deck', 'same', 'games', 'followed'): real_st[k_] += g.real[k_]
                        if g.real['conf']: real_cn += 1; real_cg += g.real['conf'][0]; real_ch += g.real['conf'][1]
                        real_hw[0] += g.real['habit'][0]; real_hw[1] += g.real['habit'][1]; real_lw[0] += g.real['learned'][0]; real_lw[1] += g.real['learned'][1]
                    else:
                        traj_games += 1; traj_sampled_won += g.traj_best_j > 0
            else:
                plan_round(m, at)
    except Exception as ex:
        log('batch failed:', repr(ex)[:300]); continue
    for g in batch:
        shard += g.rec; ch_tot += g.changed; dec_tot += len(g.rec); opp_dec += len(g.rec) if g.oplan else g.wg_n[1]; wg_games += g.wg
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
        log(f'{games_done} games planned | {dec_tot} decisions, planning changed {100 * ch_tot / max(dec_tot, 1):.0f}%' + (f' ({opp_dec} for the opponents)' if a.opp_plan else '') + f' | whole-turn tries: a sampled try beat the top-move try in {traj_sampled_won}/{traj_games}' + (f' | real games: another line won more games than the top-move line in {real_new}/{real_n} hands, tied in {real_tie} (top-move line won {100 * real_hw[0] / max(real_hw[1], 1):.0f}% of {real_hw[1]} games, learned line {100 * real_lw[0] / max(real_lw[1], 1):.0f}% of {real_lw[1]})' + f', {100 * real_sec / max(time.time() - t0, 1):.0f}% of planning time' + (f', {real_bad} replays off track' if real_bad else '')
                                 + (f' | new deals: ' + ', '.join(f'{100 * real_st[k_] / max(sum(real_st[x] for x in ("full", "swap", "deck", "same")), 1):.0f}% {t_}' for k_, t_ in (('full', 'fully re-dealt'), ('swap', 'unseen cards re-dealt'), ('deck', 'opponent deck only'), ('same', 'real deal'))) + f'; whole line played in {100 * real_st["followed"] / max(real_st["games"], 1):.0f}% of {real_st["games"]} games' if a.redeal else '')
                                 + (f' | confirmed gain {100 * real_cg / real_n:+.1f} win-% per hand (learned line re-checked on fresh games in {real_cn} hands, still better in {real_ch})' if a.confirm_games else '') if real_n else '') + (f' | hard opponent: {HARD["dec"]} decisions searched, changed {100 * HARD["changed"] / max(HARD["dec"], 1):.0f}%, {100 * HARD["sec"] / max(time.time() - t0, 1):.0f}% of time' + (f', {HARD["bad"]} replays failed' if HARD['bad'] else '') if a.hard else '') + (f' | whole-game thinking: {WG["dec"]} decisions in {wg_games} games (turns ' + '/'.join(str(x) for x in WG['turn']) + f'), both sides, look-ahead to the end of turn+{a.wg_horizon}, changed {100 * WG["changed"] / max(WG["dec"], 1):.0f}%, {100 * wg_sec / max(time.time() - t0, 1):.0f}% of time' if a.whole_game else '') + f' | hand trap in the other side\'s opening hand on {100 * HTSTAT[0] / max(HTSTAT[1], 1):.0f}% of {HTSTAT[1]} test deals' + f' | {(time.time() - t0) / games_done:.1f}s per game | model {mname}' + (f' | engine errors {YCORE.engine_errors()} (last: {YCORE.last_engine_error()})' if hasattr(YCORE, 'engine_errors') and YCORE.engine_errors() else ''))
        shard = []
    if os.path.getmtime(os.path.abspath(__file__)) != MY_MTIME:   # code updated: exit so the launcher restarts the new version
        log('search_worker.py changed on disk - restarting'); sys.exit(0)
    if games_done - last_reload >= a.reload_games:
        last_reload = games_done
        m2, n2_ = newest_model()
        if m2 is not None: m, mname = m2, n2_
