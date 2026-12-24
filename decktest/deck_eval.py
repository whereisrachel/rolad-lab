# Deck test (Dec 22, Belal OK'd stage 1): changed ROLAD lists against v8.1 on the same deals, full games.
# One frozen model plays both sides and both sides search every decision of the first --plan-turns turns (same search as
# port/strong_eval.py: top-k + extra random candidates, each finished to the end of the turn, judged by the model's value).
# A deal fixes both decks' full order and the engine seed. A changed list keeps v8.1's order: a cut card is taken out, a
# swapped-in card takes the cut card's place, an extra card goes in at a random place. The opponent's opening hand always
# holds a hand trap when its deck has one. ROLAD goes first in 2 of 3 deals.
#   python deck_eval.py MODEL --run RUNDIR --first 0 --deals 10 --lists all --procs 4 --out res.jsonl
import argparse, json, os, shutil, sys, time
import multiprocessing as mp

HERE = os.path.dirname(os.path.abspath(__file__))
OPPS = ['o_elfnote', 'o_angelechy', 'o_toon', 'o_typhoon', 'o_ladritual']
HAND_TRAPS = {14558127, 59438930, 94145021, 97268402, 42141493, 10045474, 40366667, 97045737, 6325660}   # as in port/search_worker.py
BASE = 'final-br'


def read_main(path):
    out = []
    for ln in open(path, newline=''):
        ln = ln.strip()
        if 'side' in ln or 'extra' in ln: break
        if ln.isdigit(): out.append(int(ln))
    return out


def write_lists(run, lists):
    """write each changed list as run/decks/dt_<name>.ydk (Extra Deck unchanged)"""
    # Dec 24: the training package moved to 53 cards (3 Ash); the tests keep their own base list, so rounds stay comparable
    shutil.copy(os.path.join(HERE, 'base', BASE + '.ydk'), os.path.join(run, 'decks', BASE + '.ydk'))
    txt = open(os.path.join(run, 'decks', BASE + '.ydk')).read(); extra = txt[txt.index('#extra'):]
    base = read_main(os.path.join(run, 'decks', BASE + '.ydk')); decks = {}
    for name, ch in lists.items():
        main = list(base)
        for c in ch.get('cut', []): main.remove(c)
        main += ch.get('add', [])
        assert 40 <= len(main) <= 60 and max(main.count(c) for c in main) <= 3, name
        with open(os.path.join(run, 'decks', 'dt_' + name + '.ydk'), 'w') as f: f.write('#main\n' + '\n'.join(map(str, main)) + '\n' + extra)
        decks[name] = main
    return decks


def deal(i, run):
    """deal i: opponent, ROLAD's seat, v8.1's order, the opponent's order, engine seed (the same for every list)"""
    import numpy as np
    rng = np.random.default_rng([20261222, i]); opp = OPPS[i % 5]; seat = 1 if (i // 5) % 3 == 2 else 0
    shuf = lambda n: [int(x) for x in rng.permutation(read_main(os.path.join(run, 'decks', n + '.ydk')))]
    mine, theirs = shuf(BASE), shuf(opp)
    if not any(c in HAND_TRAPS for c in theirs[:5]):
        ht = [k for k in range(5, len(theirs)) if theirs[k] in HAND_TRAPS]
        if ht: k, j = int(rng.choice(ht)), int(rng.integers(0, 5)); theirs[k], theirs[j] = theirs[j], theirs[k]
    return opp, seat, mine, theirs, int(rng.integers(1, 2**31 - 1))


def change(order, ch, i, k=6):
    import numpy as np
    rng = np.random.default_rng([777, i]); o = list(order)
    if ch.get('reshuffle'):   # check with a known answer: the same list and opening hand, the rest of the deck in a new order; must tie with v8.1
        rest = o[k:]; return o[:k] + [rest[int(x)] for x in rng.permutation(len(rest))]
    add = list(ch.get('add', []))
    for c in ch.get('cut', []):
        k = int(rng.choice([j for j, x in enumerate(o) if x == c]))
        if add: o[k] = add.pop(0)
        else: del o[k]
    for c in add: o.insert(int(rng.integers(0, len(o) + 1)), c)
    return o


def worker(a, q, out):
    raise RuntimeError('Legacy hidden-deal search retired. Use verified/playtest.py on ygoai.')


def _historical_worker(a, q, out):
    import numpy as np, torch
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'port'))
    from model import RNNAgent
    import ygoenv
    from ygoenv.ygopro import ygopro_ygoenv as Y
    from ygoai.utils import init_ygopro
    os.chdir(a.run); init_ygopro('YGOPro-v1', 'english', os.path.join(a.run, 'decks'), os.path.join(a.run, 'code_list_ours.txt'))
    torch.set_num_threads(1)
    ck = torch.load(a.model, map_location='cpu', weights_only=False); m = RNNAgent(); m.load_state_dict(ck.get('model', ck), strict=False); m.eval()
    K = ('cards_', 'global_', 'actions_', 'h_actions_'); C = a.k + a.extra; z = lambda: torch.zeros(1, m.rnn_c)
    nleg = lambda o: max(1, int((o['actions_'][0][:, 3] != 0).sum())); turn = lambda o: int(o['global_'][0][4])
    cat = lambda ms: tuple(tuple(torch.cat([x[s][i] for x in ms]) for i in range(2)) for s in range(2))

    def forward(obs, mems, mains):
        with torch.no_grad():
            (r1, r2), lg, v, _ = m.step({k: torch.from_numpy(np.concatenate([o[k] for o in obs])) for k in K}, *cat(mems), torch.tensor(mains))
        return [(tuple(x[i:i + 1] for x in r1), tuple(x[i:i + 1] for x in r2)) for i in range(len(obs))], lg, v

    def game(i, name):
        opp, RS, mine, theirs, seed = deal(i, a.run); mine = change(mine, a.changes[name], i, 5 + RS)
        if a.changes[name].get('reshuffle'): seed = seed % (2**31 - 2) + 1   # and new engine luck
        d = ('dt_' + name, opp) if RS == 0 else (opp, 'dt_' + name); O = (mine, theirs) if RS == 0 else (theirs, mine)
        envs = [ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=1, num_threads=1, seed=j + 1, deck1=d[0], deck2=d[1], max_options=128,
                            n_history_actions=32, play_mode='self', async_reset=False, greedy_reward=False, timeout=600, oppo_info=False, player=-1) for j in range(C + 1)]
        rng = np.random.default_rng([99, i]); off = [0]

        def fresh(j):
            Y.set_forced_hand(0, O[0]); Y.set_forced_hand(1, O[1]); Y.set_duel_seed(seed)
            try: o, inf = envs[j].reset()
            finally: Y.set_duel_seed(-1); Y.set_forced_hand(0, []); Y.set_forced_hand(1, [])
            return o, inf

        def search(prefix, o, mem, tp, lg, spl):
            nl = nleg(o); pri = torch.softmax(lg[0, :nl], -1).numpy(); cand = [int(x) for x in np.argsort(-pri)[:a.k]]
            rest = [x for x in range(nl) if x not in cand]
            if rest: cand += [int(x) for x in rng.choice(rest, size=min(a.extra, len(rest)), replace=False)]
            t0 = turn(o); rows = []
            for j, ca in enumerate(cand):
                e = envs[1 + j]; oo, inf = fresh(1 + j); dn, val = False, 0.0
                for k_, act in enumerate(prefix + [ca]):
                    if k_ == len(prefix) and not all(np.array_equal(oo[q_], o[q_]) for q_ in K): off[0] += 1   # the replay must land on the same position
                    tpb = int(inf['to_play'][0]); oo, r, te, tr, inf = e.step(np.array([act], np.int32))
                    if te[0] or tr[0]: dn, val = True, (1.0 if (r[0] > 0) == (tpb == tp) else -1.0); break
                rows.append([e, oo, inf, spl[0], dn, val])
            for _ in range(300):
                live = [r for r in rows if not r[4]]
                if not live: break
                tps = [int(r[2]['to_play'][0]) for r in live]
                s2, lg2, v2 = forward([r[1] for r in live], [r[3] for r in live], [t == RS for t in tps])
                for x, r in enumerate(live):
                    if turn(r[1]) > t0: vv = float(v2[x, 0]); r[5] = vv if tps[x] == tp else -vv; r[4] = True; continue
                    r[3] = s2[x]; oo, rw, te, tr, inf = r[0].step(lg2[x:x + 1].argmax(-1).numpy().astype(np.int32))
                    if te[0] or tr[0]: r[5] = 1.0 if (rw[0] > 0) == (tps[x] == tp) else -1.0; r[4] = True
                    r[1], r[2] = oo, inf
            b = int(np.argmax([r[5] for r in rows])); return cand[b], b != 0

        t0 = time.time(); o, inf = fresh(0); mem = ((z(), z()), (z(), z())); prefix = []; n = [0, 0]; ch = [0, 0]; off[0] = 0
        for _ in range(3000):
            tp = int(inf['to_play'][0]); nl = nleg(o); spl, lg, _ = forward([o], [mem], [tp == RS])
            if turn(o) <= a.plan_turns and nl > 1:
                act, c = search(prefix, o, mem, tp, lg, spl); s = 0 if tp == RS else 1; n[s] += 1; ch[s] += c
            else: act = int(lg[0, :nl].argmax())
            last_turn = turn(o); mem = spl[0]; o, r, te, tr, inf = envs[0].step(np.array([act], np.int32)); prefix.append(act)
            if te[0] or tr[0]:
                return dict(deal=i, list=name, opp=opp, first=RS == 0, win=int((tp if r[0] > 0 else 1 - tp) == RS), turns=last_turn, moves=len(prefix),
                            rolad_searched=n[0], rolad_changed=ch[0], opp_searched=n[1], opp_changed=ch[1], replay_off=off[0], secs=round(time.time() - t0))
        return dict(deal=i, list=name, opp=opp, first=RS == 0, win=None)

    while True:
        job = q.get()
        if job is None: break
        try: res = game(*job)
        except Exception as ex: res = dict(deal=job[0], list=job[1], win=None, error=repr(ex)[:300])
        out.put(res)
    out.put(None)


if __name__ == '__main__':
    raise SystemExit("Old deck test retired. Use ygoai/verified/playtest.py. No ranking generated.")
    p = argparse.ArgumentParser(); p.add_argument('model'); p.add_argument('--run', required=True); p.add_argument('--first', type=int, required=True); p.add_argument('--deals', type=int, required=True)
    p.add_argument('--lists', default='all', help='all, or names separated by commas (v8.1 is always played)'); p.add_argument('--no-base', type=int, default=0, help='1 = v8.1 already played these deals'); p.add_argument('--procs', type=int, default=4); p.add_argument('--out', required=True)
    p.add_argument('--k', type=int, default=4); p.add_argument('--extra', type=int, default=2); p.add_argument('--plan-turns', type=int, default=2); p.add_argument('--minutes', type=float, default=330)
    a = p.parse_args(); a.model, a.run = os.path.abspath(a.model), os.path.abspath(a.run); L = json.load(open(os.path.join(HERE, 'lists.json')))
    names = list(L) if a.lists == 'all' else ['v8.1'] + [x for x in a.lists.split(',') if x != 'v8.1']
    if a.no_base: names = [n for n in names if n != 'v8.1']
    a.changes = {n: L[n] for n in names}; write_lists(a.run, a.changes)
    ctx = mp.get_context('spawn'); q, out = ctx.Queue(), ctx.Queue(); jobs = [(i, n) for i in range(a.first, a.first + a.deals) for n in names]
    for j in jobs: q.put(j)
    for _ in range(a.procs): q.put(None)
    ps = [ctx.Process(target=worker, args=(a, q, out), daemon=True) for _ in range(a.procs)]
    for x in ps: x.start()
    end = time.time() + a.minutes * 60; done = got = bad = 0
    with open(a.out, 'a') as f:
        while done < a.procs and time.time() < end:
            try: r = out.get(timeout=30)
            except Exception:
                if not any(x.is_alive() for x in ps): break
                continue
            if r is None: done += 1; continue
            got += 1; bad += r['win'] is None; f.write(json.dumps(r) + '\n'); f.flush(); print(json.dumps(r), flush=True)
    for x in ps: x.terminate()
    print(f'DECKTEST {got}/{len(jobs)} games, {bad} failed', flush=True); sys.exit(0 if got == len(jobs) and bad == 0 else 1)
