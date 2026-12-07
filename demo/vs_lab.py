# Same-hands benchmark: the AI plays turn 1 on the lab's own hands (same deck order, opponent passes, like the lab),
# top move only. Compare its board with the lab's best line on that hand.
import sys, os, json, glob, random, collections, argparse
import numpy as np, torch
ap = argparse.ArgumentParser()
ap.add_argument('model'); ap.add_argument('n', type=int, nargs='?', default=300)
ap.add_argument('--lines', default='/tmp/lib/in'); ap.add_argument('--run', default='/tmp/h2hrun')
ap.add_argument('--ygo-cdb', default='/tmp/ext/ygo-agent/assets/locale/en/cards.cdb'); ap.add_argument('--edo-cdb', default=None)
ap.add_argument('--part', type=int, default=0); ap.add_argument('--parts', type=int, default=1, help='split the hands across processes')
args = ap.parse_args(); model_path, N = args.model, args.n
sys.argv = ['x', '--lines', args.lines, '--run', args.run, '--ygo-cdb', args.ygo_cdb] + (['--edo-cdb', args.edo_cdb] if args.edo_cdb else [])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.environ.get('YGOAI_PORT', '/tmp/port/ygoai_torch'))
import align as A
from model import RNNAgent
torch.set_num_threads(int(os.environ.get('OMP_NUM_THREADS', 2)))
m = RNNAgent(); m.load_state_dict(torch.load(model_path, map_location='cpu', weights_only=False)['model'], strict=False); m.eval()
K = ('cards_', 'global_', 'actions_', 'h_actions_')
hands = collections.defaultdict(list)
for f in glob.glob(os.path.join(args.lines, '*.json')):
    d = json.load(open(f))
    if not d['raw']: continue
    medi = any('Medicurius' in x.get('label', '') and ('Link Summon' in x.get('label', '') or 'Special Summon' in x.get('label', '')) for x in d['raw'])
    hands[tuple(sorted(d['order'][:5]))].append((medi, d))
keys = sorted(hands); random.Random(7).shuffle(keys); keys = keys[:N][args.part::args.parts]
MEDI = 4063756; res = collections.Counter(); boards = collections.Counter()
import sqlite3; NM = sqlite3.connect(args.ygo_cdb)
nm = lambda c: (NM.execute('select name from texts where id=?', (c,)).fetchone() or [str(c)])[0]
for key in keys:
    lab_medi = any(x[0] for x in hands[key]); d = hands[key][0][1]
    order = [A.canon(c) if A.canon(c) in A.DECK_CANON else c for c in d['order']]; order = [14558127 if c == 14558128 else c for c in order]
    seed = A.first_seed(order)
    if seed is None: continue
    o, inf = A.fresh(order, seed)
    z = torch.zeros(1, m.rnn_c); r1, r2 = (z, z.clone()), (z.clone(), z.clone())
    for step in range(400):
        tp = int(inf['to_play'][0]); nl = max(1, int((o['actions_'][0][:, 3] != 0).sum()))
        ob = {k: torch.from_numpy(o[k]) for k in K}
        with torch.no_grad():
            (n1, n2), lg, v, _ = m.step(ob, r1, r2, torch.tensor([tp == 0]), torch.zeros(1, dtype=torch.bool))
        r1, r2 = n1, n2
        x = int(lg[0, :nl].argmax()) if tp == 0 else A.opp_default(A.options(o))
        o, rw, te, tr, inf = A.ENV.step(np.array([x], np.int32))
        if te[0] or tr[0] or int(o['global_'][0][4]) > 1: break
    board = [A.CID2CODE.get((int(r[0]) << 8) | int(r[1]), 0) for r in o['cards_'][0] if r[2] == 3 and r[4] == (1 if int(inf['to_play'][0]) == 1 else 0)]
    ai_medi = MEDI in board
    for c in set(board): boards[nm(c)] += 1
    res['hands'] += 1; res['lab_medi'] += lab_medi; res['ai_medi'] += ai_medi; res['both'] += lab_medi and ai_medi
    res['ai_only'] += ai_medi and not lab_medi; res['monsters'] += len(board)
print(json.dumps({**res, 'model': os.path.basename(model_path)}))
print('BOARD', json.dumps(boards.most_common(12)))
