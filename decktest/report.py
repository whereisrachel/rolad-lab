# Adds up deck-test results: each list's win % minus v8.1's on the same deals, with a 95% range. python report.py FILE.jsonl ...
import collections, json, math, sys
G = {}; bad = 0
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        if r.get('win') is None: bad += 1
        else: G[(r['deal'], r['list'])] = r
B = {d: r for (d, n), r in G.items() if n == 'v8.1'}
print(f'{len(G)} games, {bad} failed, replays off track {sum(r.get("replay_off", 0) for r in G.values())}, average {sum(r["secs"] for r in G.values()) / max(len(G), 1):.0f} s per game')
f = lambda rs: f'{100 * sum(r["win"] for r in rs) / len(rs):.0f}%' if rs else '-'
print('v8.1', f(list(B.values())), '1st', f([r for r in B.values() if r['first']]), '2nd', f([r for r in B.values() if not r['first']]))
rows = []
for n in sorted({n for _, n in G} - {'v8.1'}):
    P = [(r, B[d]) for (d, m), r in G.items() if m == n and d in B]; D = [a['win'] - b['win'] for a, b in P]; k = len(D)
    if k < 2: continue
    mu = sum(D) / k; se = math.sqrt(sum((x - mu) ** 2 for x in D) / (k - 1) / k); by = collections.defaultdict(list)
    for (a, b), x in zip(P, D): by['1st' if a['first'] else '2nd'].append(x); by[a['opp'][2:]].append(x)
    ch = lambda c: sum(a['rolad_' + c] for a, _ in P)
    rows.append((mu, f'{n:22s} {100 * mu:+5.1f} (95% {100 * (mu - 1.96 * se):+.1f} to {100 * (mu + 1.96 * se):+.1f}) on {k} deals, differs {sum(x != 0 for x in D)} | ' + ' '.join(f'{q} {100 * sum(v) / len(v):+.0f}' for q, v in sorted(by.items())) + f' | thinking changed {100 * ch("changed") / max(ch("searched"), 1):.0f}%'))
for _, t in sorted(rows, reverse=True): print(t)
