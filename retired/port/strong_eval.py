# Strong-opponent test (Dec 8): does ROLAD's play hold up when the opponent plays its key turns with the planner's search?
# Each deal is played twice from the same seed:
#   normal  - both sides play the model's top move (the usual full-game test);
#   strong  - the opponent searches every decision of the first --plan-turns turns (its own combo and its interruptions):
#             top-k + extra random candidates, each finished to the end of that turn with top moves and judged by the
#             model's value from the opponent's side (or the result if the game ends). ROLAD always plays its top move.
# The paired gap (normal win % - strong win %) shows how much a stronger opponent finds in ROLAD's lines.
#   python strong_eval.py MODEL --opp o_elfnote --rolad-seat 0 --games 50 --run RUNDIR --out res.jsonl
import argparse, os, sys, time, json
import numpy as np, torch
torch.backends.cudnn.enabled = False
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import RNNAgent
p = argparse.ArgumentParser()
p.add_argument('model'); p.add_argument('--opp', required=True); p.add_argument('--rolad', default='final-br')
p.add_argument('--rolad-seat', type=int, default=0, help='0 = ROLAD goes first, 1 = ROLAD goes second')
p.add_argument('--games', type=int, default=50); p.add_argument('--run', required=True)
p.add_argument('--k', type=int, default=4); p.add_argument('--extra', type=int, default=2); p.add_argument('--plan-turns', type=int, default=2)
p.add_argument('--seed', type=int, default=1); p.add_argument('--out', default=None); p.add_argument('--max-steps', type=int, default=3000)
# Dec 21 (Belal chose whole-game thinking): every --think-every-th deal is also played a third time with ROLAD thinking too
# (the same search on its own decisions of the first --plan-turns turns, judged by its own model). 'think' vs 'strong' on the
# same deals shows what thinking adds against the searching opponent.
p.add_argument('--think-every', type=int, default=0, help='0 = off')
p.add_argument('--opp-model', default=None, help='a FIXED model for the opponent (its moves, its search and its judging); default: the same model for both sides')
a = p.parse_args()
import ygoenv
from ygoenv.ygopro import ygopro_ygoenv as YCORE
from ygoai.utils import init_ygopro
os.chdir(a.run)
init_ygopro('YGOPro-v1', 'english', os.path.join(a.run, 'decks'), os.path.join(a.run, 'code_list_ours.txt'))
torch.set_num_threads(int(os.environ.get('OMP_NUM_THREADS', 1)))
ck = torch.load(a.model, map_location='cpu', weights_only=False)
m = RNNAgent(); m.load_state_dict(ck['model'] if 'model' in ck else ck, strict=False); m.eval()
OM = None   # Dec 10: optional fixed opponent model, so ROLAD's progress can be measured against an opponent that doesn't change
if a.opp_model:
    ck2 = torch.load(a.opp_model, map_location='cpu', weights_only=False)
    OM = RNNAgent(); OM.load_state_dict(ck2['model'] if 'model' in ck2 else ck2, strict=False); OM.eval()
K = ('cards_', 'global_', 'actions_', 'h_actions_')
RS = a.rolad_seat; OS = 1 - RS
d1, d2 = (a.rolad, a.opp) if RS == 0 else (a.opp, a.rolad)
C = a.k + a.extra
ENVS = [ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=1, num_threads=1, seed=i + 1, deck1=d1, deck2=d2, max_options=128,
                    n_history_actions=32, play_mode='self', async_reset=False, greedy_reward=False, timeout=600, oppo_info=False, player=-1)
        for i in range(C + 1)]
rng = np.random.default_rng(a.seed)
z = lambda: torch.zeros(1, m.rnn_c)
CODES = [int(l.split()[0]) for l in open(os.path.join(a.run, 'code_list_ours.txt')) if l.strip()]
MEDI = 4063756   # Mediclius the Extraordinary Power Patron


def rolad_monsters(o, inf):
    """codes of ROLAD's face-up monsters (cards_ rows: cid_hi, cid_lo, location 3 = monster zone, seq, controller relative to the player to move)"""
    me = 0 if int(inf['to_play'][0]) == RS else 1; out = []
    for r in o['cards_'][0]:
        cid = (int(r[0]) << 8) | int(r[1])
        if int(r[2]) == 3 and int(r[4]) == me and 0 < cid <= len(CODES): out.append(CODES[cid - 1])
    return out


def fresh(seed, slot):
    e = ENVS[slot]; YCORE.set_duel_seed(int(seed)); o, inf = e.reset(); YCORE.set_duel_seed(-1)
    return e, o, inf


def stack(obs_list): return {k: torch.from_numpy(np.concatenate([ob[k] for ob in obs_list])) for k in K}


def cat_mem(ms): return (tuple(torch.cat([x[0][i] for x in ms]) for i in range(2)), tuple(torch.cat([x[1][i] for x in ms]) for i in range(2)))


def _step(model_, ob, mems, mains):
    with torch.no_grad():
        (n1, n2), lg, v, _ = model_.step(ob, *cat_mem(mems), torch.tensor(mains), torch.zeros(len(mems), dtype=torch.bool))
    return [((n1[0][i:i + 1], n1[1][i:i + 1]), (n2[0][i:i + 1], n2[1][i:i + 1])) for i in range(len(mems))], lg, v


def forward(obs_list, mems, mains, vside=None):
    """one model: as before. With --opp-model each model keeps its own memory of the whole game (mem = (ROLAD model's, opponent
    model's)); moves come from the side to move's own model and values (used only by the opponent's search) from the opponent's model"""
    ob = stack(obs_list)
    if OM is None: return _step(m, ob, mems, mains)
    nR, lgR, _ = _step(m, ob, [x[0] for x in mems], mains)
    nO, lgO, vO = _step(OM, ob, [x[1] for x in mems], mains)
    if vside == RS: vO = _step(m, ob, [x[0] for x in mems], mains)[2]   # ROLAD thinking judges with its own model
    return [(x, y) for x, y in zip(nR, nO)], torch.where(torch.tensor(mains)[:, None], lgR, lgO), vO


nleg = lambda o: max(1, int((o['actions_'][0][:, 3] != 0).sum()))
turn = lambda o: int(o['global_'][0][4])


def search(seed, prefix, o, mem, tp):
    """the move of side tp (the opponent, or ROLAD when it thinks too) at this decision: best of top-k + extra random
    candidates, each finished to the end of the turn."""
    nl = nleg(o); spl, lg, _ = forward([o], [mem], [tp == RS])   # ROLAD is the 'main' player all game (memory slot)
    pri = torch.softmax(lg[0, :nl], -1).numpy(); cand = [int(x) for x in np.argsort(-pri)[:a.k]]
    rest = [x for x in range(nl) if x not in cand]
    if rest: cand += [int(x) for x in rng.choice(rest, size=min(a.extra, len(rest)), replace=False)]
    t0 = turn(o); rows = []
    for j, ca in enumerate(cand):
        e, oo, inf = fresh(seed, 1 + j); dn, val = False, 0.0
        for act in prefix + [ca]:
            tpb = int(inf['to_play'][0]); oo, r, te, tr, inf = e.step(np.array([act], np.int32))
            if te[0] or tr[0]: dn, val = True, (1.0 if (r[0] > 0) == (tpb == tp) else -1.0); break
        rows.append([e, oo, inf, spl[0], dn, val])
    for _ in range(300):
        live = [r for r in rows if not r[4]]
        if not live: break
        tps = [int(r[2]['to_play'][0]) for r in live]
        s2, lg2, v2 = forward([r[1] for r in live], [r[3] for r in live], [t == RS for t in tps], tp)
        for i, r in enumerate(live):
            if turn(r[1]) > t0: vv = float(v2[i, 0]); r[5] = vv if tps[i] == tp else -vv; r[4] = True; continue
            r[3] = s2[i]; oo, rw, te, tr, inf = r[0].step(lg2[i:i + 1].argmax(-1).numpy().astype(np.int32))
            if te[0] or tr[0]: r[5] = 1.0 if (rw[0] > 0) == (tps[i] == tp) else -1.0; r[4] = True
            r[1], r[2] = oo, inf
    return cand[int(np.argmax([r[5] for r in rows]))], int(np.argmax(pri) != cand[int(np.argmax([r[5] for r in rows]))])


def play(seed, strong, think=False):
    e, o, inf = fresh(seed, 0); mem = ((z(), z()), (z(), z())) if OM is None else (((z(), z()), (z(), z())), ((z(), z()), (z(), z()))); prefix = []; searched = changed = 0; board = None
    for _ in range(a.max_steps):
        tp = int(inf['to_play'][0]); nl = nleg(o)
        if ((strong and tp == OS) or (think and tp == RS)) and turn(o) <= a.plan_turns and nl > 1:
            spl, _, _ = forward([o], [mem], [tp == RS]); act, ch = search(seed, prefix, o, mem, tp)
            if tp == OS: searched += 1; changed += ch
            mem = spl[0]   # the search replays the deal in envs 1..C; env 0 keeps this game
        else:
            spl, lg, _ = forward([o], [mem], [tp == RS]); act = int(lg[0, :nl].argmax()); mem = spl[0]
        o, r, te, tr, inf = e.step(np.array([act], np.int32)); prefix.append(act)
        if board is None and RS == 0 and not (te[0] or tr[0]) and turn(o) >= 2: board = rolad_monsters(o, inf)   # ROLAD's turn-1 end board
        if te[0] or tr[0]:
            win_seat = tp if r[0] > 0 else 1 - tp
            return dict(win=int(win_seat == RS), turns=turn(o), searched=searched, changed=changed, board=board or [])
    return None


t0 = time.time(); out = open(a.out, 'a') if a.out else None; res = []
for g in range(a.games):
    seed = int(rng.integers(1, 2**31 - 1))
    n = play(seed, False); s = play(seed, True)
    if n is None or s is None: continue
    row = dict(opp=a.opp, rolad_first=RS == 0, seed=seed, normal=n['win'], strong=s['win'], searched=s['searched'], changed=s['changed'])
    if a.think_every and g % a.think_every == 0:
        t_ = play(seed, True, True)
        if t_ is not None: row['think'] = t_['win']
    if RS == 0: row.update(medi_n=int(MEDI in n['board']), medi_s=int(MEDI in s['board']), mons_n=len(n['board']), mons_s=len(s['board']), board_s=s['board'])
    res.append(row)
    if out: out.write(json.dumps(row) + '\n'); out.flush()
nw = np.mean([r['normal'] for r in res]) if res else float('nan'); sw = np.mean([r['strong'] for r in res]) if res else float('nan')
print('STRONG ' + json.dumps(dict(opp=a.opp, opp_model=os.path.basename(a.opp_model) if a.opp_model else None, rolad_first=RS == 0, games=len(res), normal=round(float(nw), 3), strong=round(float(sw), 3),
                                  searched=int(sum(r['searched'] for r in res)),
                                  think_g=int(sum(1 for r in res if 'think' in r)), think_w=int(sum(r['think'] for r in res if 'think' in r)), think_s=int(sum(r['strong'] for r in res if 'think' in r)), changed=int(sum(r['changed'] for r in res)),
                                  # ROLAD going first: strong games split by whether its turn-1 board (after the opponent's searched interruptions) had Mediclius
                                  medi_g=int(sum(r.get('medi_s', 0) for r in res)), medi_w=int(sum(r['strong'] for r in res if r.get('medi_s'))),
                                  nomedi_g=int(sum(1 - r['medi_s'] for r in res if 'medi_s' in r)), nomedi_w=int(sum(r['strong'] for r in res if 'medi_s' in r and not r['medi_s'])),
                                  secs=round(time.time() - t0))), flush=True)
