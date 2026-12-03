#!/usr/bin/env python3
"""Value model v0: predict who wins from a board snapshot.
Reads calib3 results json files (games with 'states'), builds one row per (snapshot, perspective),
trains logistic regression and gradient boosting, and compares with the hand-written board score
(the 'board X vs Y' numbers logged at the end of each turn, plus LP difference / 2000 — the lab's own tie-break)."""
import json, sys, re, random, math
import numpy as np
sys_path_added = None  # cardvec.py sits next to this file (script dir is on sys.path); retrain.py adds it too
from cardvec import build as _cvbuild
CV = _cvbuild(48); Z0 = np.zeros(48)
def zv(codes):
    v = np.zeros(48)
    for c in codes: v += CV.get(c, Z0)
    return list(v)
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score, accuracy_score, log_loss
from scipy.sparse import hstack, csr_matrix

files = sys.argv[1:]
games = []
for f in files:
    for g in json.load(open(f)):
        if g.get('states') and g.get('p') in (0, 1):
            games.append(g)
print(f'{len(games)} games with snapshots')

H = 2 ** 14  # hashed card features
def hcode(prefix, code): return (hash((prefix, code)) & 0x7fffffff) % H

def side_dense(s):
    m, sz = s.get('m', []), s.get('s', [])
    atk = [x[3] or 0 for x in m if (x[2] & 0x5)]
    up_st = sum(1 for x in sz if x[2] & 0x5); down_st = len(sz) - up_st
    return [len(s.get('hand', [])), s.get('deck', 0) / 40, len(m), up_st, down_st, len(s.get('gy', [])) / 10,
            len(s.get('ban', [])) / 10, sum(atk) / 10000, (max(atk) if atk else 0) / 5000,
            sum(1 for x in m if x[2] & 0x3) / 5] + zv([x[0] for x in m]) + zv([x[0] for x in sz]) + zv(s.get('hand', [])) + zv(s.get('gy', []))

OPPS=['o_toon','o_elfnote','o_typhoon','o_angelechy']
def row(st, me, turn_player, opp=None):
    a, b = st['p'][me], st['p'][1 - me]
    lp = st['lp']
    dense = [lp[me] / 8000, lp[1 - me] / 8000, (lp[me] - lp[1 - me]) / 8000, st['turn'] / 10,
             1.0 if turn_player == me else 0.0, 1.0 if st['tag'] == 'end' else 0.0] + side_dense(a) + side_dense(b) + [1.0 if opp == o else 0.0 for o in OPPS] + [1.0 if me == 0 else 0.0]
    sparse = []
    for c in a.get('hand', []): sparse.append(hcode('mh', c))
    for x in a.get('m', []): sparse.append(hcode('mm', x[0]))
    for x in a.get('s', []): sparse.append(hcode('ms' + ('u' if x[2] & 0x5 else 'd'), x[0]))
    for c in a.get('gy', []): sparse.append(hcode('mg', c))
    for x in b.get('m', []): sparse.append(hcode('tm', x[0]))
    for x in b.get('s', []): sparse.append(hcode('ts' + ('u' if x[2] & 0x5 else 'd'), x[0]))
    for c in b.get('gy', []): sparse.append(hcode('tg', c))
    sparse.append(hcode('th', len(b.get('hand', []))))
    return dense, sparse

def baseline_from_log(g, T):
    for l in g.get('log', []):
        m = re.match(rf'T{T} (you|opp): board ([\d.]+) vs ([\d.]+) .*LP you (-?\d+) / opp (-?\d+)', l)
        if m:
            a, b = float(m[2]), float(m[3])
            mine, theirs = (a, b) if m[1] == 'you' else (b, a)
            return (mine - theirs) + (int(m[4]) - int(m[5])) / 2000
    return None

rows, labels, groups, base, is_end = [], [], [], [], []
for gi, g in enumerate(games):
    first_me = g['side'] == 'first'
    T_start = None
    for st in g['states']:
        if 'p' not in st: continue
        # Dec 3 fix: fullgame takes the 'end' snapshot after the engine has moved to the next turn, so st['turn'] is T+1
        # there. Label it as the turn just played (as the search sees it at play time) and read THAT turn's hand-written
        # score — before this, end rows read the next turn's log line (a look-ahead leak) and had the wrong turn player.
        if st['tag'] == 'start': T_start = st['turn']
        elif T_start is not None and st['turn'] != T_start: st = {**st, 'turn': T_start}
        T = st['turn']; tp = 0 if ((T % 2 == 1) == first_me) else 1
        for me in (0, 1):
            d, s = row(st, me, tp, g.get('opp'))
            rows.append((d, s)); labels.append(g['p'] if me == 0 else 1 - g['p']); groups.append(gi)
            b = baseline_from_log(g, T) if st['tag'] == 'end' else None
            base.append(None if b is None else (b if me == 0 else -b)); is_end.append(st['tag'] == 'end')

n = len(rows); D = np.array([r[0] for r in rows], dtype=float)
ri, ci = [], []
for i, r in enumerate(rows):
    for c in r[1]: ri.append(i); ci.append(c)
S = csr_matrix((np.ones(len(ri)), (ri, ci)), shape=(n, H))
y = np.array(labels); grp = np.array(groups)
rng = random.Random(7); gids = list(range(len(games))); rng.shuffle(gids); test_g = set(gids[: len(gids) // 5])
te = np.array([g in test_g for g in grp]); tr = ~te
print(f'{n} rows ({tr.sum()} train / {te.sum()} test), test games {len(test_g)}')

X = hstack([csr_matrix(D), S]).tocsr()
lr = LogisticRegression(C=0.3, max_iter=3000).fit(X[tr], y[tr]); p_lr = lr.predict_proba(X[te])[:, 1]
gb = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31).fit(D[tr], y[tr]); p_gb = gb.predict_proba(D[te])[:, 1]

endm = np.array(is_end) & te & np.array([b is not None for b in base])
bvals = np.array([b if b is not None else 0 for b in base])
def rep(name, p, mask):
    yy = y[mask]
    print(f'  {name:34s} AUC {roc_auc_score(yy, p):.3f}  accuracy {accuracy_score(yy, p > 0.5):.3f}')
print('All test snapshots:')
rep('logistic (counts + cards)', p_lr, te)
rep('boosting (counts only)', p_gb, te)
idx = np.where(te)[0]; pos = {j: k for k, j in enumerate(idx)}
sel = [pos[j] for j in np.where(endm)[0]]
print(f'End-of-turn test snapshots with a hand-written score ({len(sel)}):')
yy = y[endm]
print(f'  {"hand-written board score":34s} AUC {roc_auc_score(yy, bvals[endm]):.3f}  accuracy {accuracy_score(yy, bvals[endm] > 0):.3f}')
rep('logistic (counts + cards)', p_lr[sel], endm)
rep('boosting (counts only)', p_gb[sel], endm)
turns=np.array([0]*n); k=0
for gi,g in enumerate(games):
    for st in g['states']:
        if 'p' not in st: continue
        for me in (0,1): turns[k]=st['turn']; k+=1
bf=np.array([[b if b is not None else 0, 1.0 if b is None else 0.0] for b in base]); D2=np.hstack([D,bf])
gb2 = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=31).fit(D2[tr], y[tr]); p_gb2 = gb2.predict_proba(D2[te])[:, 1]
for T in (2,3,4):
    mk = endm & (turns==T); sl=[pos[j] for j in np.where(mk)[0]]
    yy=y[mk]
    print(f'T{T} end ({mk.sum()}): hand-written {roc_auc_score(yy,bvals[mk]):.3f} | logistic {roc_auc_score(yy,p_lr[sl]):.3f} | boosting {roc_auc_score(yy,p_gb[sl]):.3f} | boosting+hand {roc_auc_score(yy,p_gb2[sl]):.3f}')
mk=endm; sl=[pos[j] for j in np.where(mk)[0]]
print('all end: boosting+hand', round(roc_auc_score(y[mk],p_gb2[sl]),3), 'features', D2.shape[1])
