#!/usr/bin/env python3
"""One-command retrain of the learned judge (for the self-play loop; runs on a GitHub runner or anywhere).
python3 learn/retrain.py OUT.json results1.json results2.json ...
Trains the combined judge (counts + card-text vectors + matchup + hand-written score) on every game with board
snapshots, prints held-out AUC vs the hand-written score, then refits on all data and writes the JS model file."""
import sys, json, glob, os, random
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
HERE = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1]; sys.argv = [sys.argv[0]] + sys.argv[2:]
src = open(os.path.join(HERE, 'train_value.py')).read().split("rng = random.Random(7)")[0]
sys.path.insert(0, HERE)
g = {'__name__': 'trainer'}; exec(compile(src, 'train_value', 'exec'), g)
D, y, base, games, groups, is_end = g['D'], np.array(g['labels']), g['base'], g['games'], np.array(g['groups']), np.array(g['is_end'])
bf = np.array([[b if b is not None else 0, 1.0 if b is None else 0.0] for b in base]); X = np.hstack([D, bf])
rng = random.Random(7); ids = list(range(len(games))); rng.shuffle(ids); test = set(ids[: len(ids) // 5]); te = np.array([k in test for k in groups])
m = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=31).fit(X[~te], y[~te])
endm = te & is_end & np.array([b is not None for b in base]); bv = np.array([b if b is not None else 0 for b in base])
p = m.predict_proba(X[te])[:, 1]; pos = {j: k for k, j in enumerate(np.where(te)[0])}; sel = [pos[j] for j in np.where(endm)[0]]
print(f'held-out end-of-turn AUC: hand-written {roc_auc_score(y[endm], bv[endm]):.3f} | learned {roc_auc_score(y[endm], p[sel]):.3f} ({len(games)} games)')
m = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=31).fit(X, y)
trees = [[[int(n['feature_idx']), float(n['num_threshold']), int(n['left']), int(n['right']), int(n['is_leaf']), float(n['value']), int(n['missing_go_to_left'])] for n in pr[0].nodes] for pr in m._predictors]
codes = set()
for f in glob.glob(os.path.join(HERE, '..', 'decks', '*.ydk')):
    for l in open(f):
        l = l.strip()
        if l.isdigit(): codes.add(int(l))
CV = g['CV']; cv = {str(c): [round(float(x), 5) for x in CV[c]] for c in codes if c in CV}
json.dump({'base': float(np.ravel(m._baseline_prediction)[0]), 'trees': trees, 'nfeat': X.shape[1], 'cv': cv, 'dim': 48, 'opps': g['OPPS'], 'games': len(games)}, open(out, 'w'))
print('wrote', out, X.shape[1], 'features')
