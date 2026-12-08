# Demonstrations for the ROLAD AI (Dec 6): the old lab's engine-tested turn-1 lines, replayed inside the AI's engine.
#   align  - work out, for a slice of the lab lines, the engine moves that reproduce each line; upload the result
#            (dscript-<slice>of<n>.jsonl) to the hub. Model-independent; done once.
#   record - replay the aligned lines with the newest model alongside (so each example carries the model's own memory) and
#            upload demo shards (demo-<ms>-<who>.npz) for the trainers; the hub keeps the newest --keep of them.
import os, sys, json, glob, time, argparse, subprocess, random, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubc

p = argparse.ArgumentParser()
p.add_argument('mode', choices=['align', 'record'])
p.add_argument('--rt', required=True, help='unpacked runtime package (run/, ygo-agent/)')
p.add_argument('--data', required=True, help='unpacked lab lines package (lines/, cdb/)')
p.add_argument('--slice', type=int, default=0); p.add_argument('--of', type=int, default=1)
p.add_argument('--who', default='gh-demos')
p.add_argument('--lines-per-run', type=int, default=600, help='record: lines replayed per run (random sample)')
p.add_argument('--keep', type=int, default=16, help='record: demo shards kept on the hub')
a = p.parse_args()
a.rt, a.data = os.path.abspath(a.rt), os.path.abspath(a.data)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(HERE, 'demo'); PORT = os.path.join(HERE, 'port')
env = dict(os.environ, YGOAI_PORT=PORT)
common = ['--run', os.path.join(a.rt, 'run'), '--edo-cdb', os.path.join(a.data, 'cdb', 'cards.cdb'),
          '--ygo-cdb', os.path.join(a.rt, 'ygo-agent', 'assets', 'locale', 'en', 'cards.cdb')]
work = os.path.abspath('demo-work'); os.makedirs(work, exist_ok=True)

if a.mode == 'align':
    n = os.cpu_count() or 2; procs = []; outs = []
    for k in range(n):   # one process per core; this machine's slice is split again between them
        out = os.path.join(work, f'al-{a.slice}-{k}.jsonl'); outs.append(out)
        cmd = [sys.executable, os.path.join(DEMO, 'align.py'), '--lines', os.path.join(a.data, 'lines'), '--start', str(a.slice + k * a.of),
               '--stride', str(a.of * n), '--n', '100000', '--out', out] + common
        procs.append(subprocess.Popen(cmd, env=env, stdout=open(out + '.log', 'w'), stderr=subprocess.STDOUT))
    for pr in procs: pr.wait()
    merged = os.path.join(work, f'dscript-{a.slice:02d}of{a.of:02d}.jsonl')
    with open(merged, 'w') as f:
        for out in outs:
            if os.path.exists(out): f.write(open(out).read())
    rows = [json.loads(l) for l in open(merged)]
    full = sum(1 for r in rows if r.get('ok')); dec = sum(r.get('n_dec', 0) for r in rows)
    reach = [r['reach'] / max(1, r['n_hard']) for r in rows if 'reach' in r]
    msg = f'align slice {a.slice}/{a.of}: {len(rows)} lines, {full} replayed fully, mean reach {sum(reach) / max(1, len(reach)):.2f}, {dec} demo decisions'
    print(msg); hubc.put(os.path.basename(merged), merged); hubc.log(a.who, msg)
    for out in outs: print(open(out + '.log').read()[-600:])
else:
    model, step = hubc.newest('model-')
    if not model: sys.exit('no model on the hub')
    mp = os.path.join(work, model); hubc.get(model, mp)
    n = os.cpu_count() or 2
RECORD = False   # Dec 8 (Belal): the AI learns only from its own games - no lab demonstrations, no lab benchmark
if a.mode == 'record' and RECORD:
    scripts = []
    for x in hubc.ls('dscript-'):
        fp = os.path.join(work, x['name']); hubc.get(x['name'], fp); scripts.append(fp)
    if not scripts: sys.exit('no aligned lines on the hub yet')
    lines = [l for fp in scripts for l in open(fp) if '"acts"' in l]
    random.seed(); random.shuffle(lines)
    n = os.cpu_count() or 2; per = min(len(lines), a.lines_per_run) // n + 1; procs = []
    for k in range(n):
        part = os.path.join(work, f'sample-{k}.jsonl'); open(part, 'w').writelines(lines[k * per:(k + 1) * per])
        cmd = [sys.executable, os.path.join(DEMO, 'record.py'), '--aligned', part, '--model', mp, '--out', os.path.join(work, 'shards'),
               '--prefix', f'demo{k}'] + common
        procs.append(subprocess.Popen(cmd, env=dict(env, OMP_NUM_THREADS='1'), stdout=open(part + '.log', 'w'), stderr=subprocess.STDOUT))
    for pr in procs: pr.wait()
    sent = 0
    for f in sorted(glob.glob(os.path.join(work, 'shards', 'demo*.npz'))):
        ms = re.sub(r'\D', '', os.path.basename(f).split('_', 1)[1])[:13]
        hubc.put(f'demo-{ms}-{a.who}-{sent}.npz', f); sent += 1
    old = [x['name'] for x in hubc.ls('demo-')][:-a.keep]
    if old: hubc.delete(old)
    logs = ' | '.join(open(os.path.join(work, f'sample-{k}.jsonl.log')).read().strip().splitlines()[-1][:160] for k in range(n))
    msg = f'recorded {sent} demo shards with {model} ({step / 1e6:.1f}M); {logs}'
    print(msg); hubc.log(a.who, msg)
    # same-hands benchmark: the model plays turn 1 on 150 of the lab's hands (top move, opponent passes) - how often it
    # ends on Mediclius compared with the lab's own lines on those hands. Runs on every new model, PC on or off.
    bench = []
    for k in range(n):
        out = os.path.join(work, f'bench-{k}.log')
        cmd = [sys.executable, os.path.join(DEMO, 'vs_lab.py'), mp, '150', '--part', str(k), '--parts', str(n),
               '--lines', os.path.join(a.data, 'lines')] + common
        bench.append((subprocess.Popen(cmd, env=dict(env, OMP_NUM_THREADS='1'), stdout=open(out, 'w'), stderr=subprocess.STDOUT), out))
    tot = collections.Counter(); boards = collections.Counter()
    for pr, out in bench:
        pr.wait()
        for l in open(out):
            if l.startswith('{'): tot.update({k2: v for k2, v in json.loads(l).items() if isinstance(v, int)})
            elif l.startswith('BOARD '): boards.update(dict(json.loads(l[6:])))
    if tot['hands']:
        top = ', '.join(f'{c} {v}' for c, v in boards.most_common(6))
        msg = (f"same-hands benchmark {model} ({step / 1e6:.1f}M): Mediclius {tot['ai_medi']}/{tot['hands']} (lab {tot['lab_medi']}; "
               f"both {tot['both']}, AI-only {tot['ai_only']}) | monsters {tot['monsters']} | most-made: {top}")
    else:
        msg = 'same-hands benchmark failed: ' + ' / '.join(open(o).read()[-200:] for _, o in bench[:1])
    print(msg); hubc.log(a.who, msg)
if a.mode == 'record':
    # full games against each opponent list (the AI pilots both sides, top moves, hand traps included), ROLAD going first and
    # going second: the win rates the card tests will be judged by.
    rd = os.path.join(a.rt, 'run'); seen = set(); opps = []
    for f in sorted(glob.glob(os.path.join(rd, 'decks', '*.ydk'))):
        d = os.path.basename(f)[:-4]; body = open(f, 'rb').read().split(b'#main', 1)[-1].replace(b'\r', b'')
        if d != 'final-br' and body not in seen: seen.add(body); opps.append(d)
    cells = [(o, s) for o in opps for s in (0, 1)]; wins = {}
    for i in range(0, len(cells), n):
        ps = []
        for o, s in cells[i:i + n]:
            cmd = [sys.executable, os.path.join(PORT, 'h2h.py'), mp, mp, '--opp', o, '--rolad-seat', str(s), '--games', '200',
                   '--envs', '16', '--threads', '1', '--run', rd]
            ps.append(((o, s), subprocess.Popen(cmd, env=dict(env, OMP_NUM_THREADS='1'), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)))
        for key, pr in ps:
            txt = pr.communicate()[0]; mm = re.search(r'H2H (\{.*\})', txt)
            if mm:
                j = json.loads(mm.group(1)); wins[key] = (j['rolad_win_A'] * j['nA'] + j['rolad_win_B'] * j['nB']) / max(1, j['nA'] + j['nB'])
    if wins:
        parts = [f"{o[2:]} {100 * wins.get((o, 0), float('nan')):.0f}/{100 * wins.get((o, 1), float('nan')):.0f}" for o in opps]
        f1 = sum(wins[k] for k in wins if k[1] == 0) / max(1, sum(1 for k in wins if k[1] == 0)); f2 = sum(wins[k] for k in wins if k[1] == 1) / max(1, sum(1 for k in wins if k[1] == 1))
        msg = f"full games {model} ({step / 1e6:.1f}M), ROLAD win % going 1st/2nd, 200 games each: " + ', '.join(parts) + f" | avg {100 * f1:.0f}/{100 * f2:.0f}"
    else:
        msg = 'full-game matchups failed'
    print(msg); hubc.log(a.who, msg)
    # ladder: the newest model against a fixed panel of past bests (branch ygoai-panel), both sides of Elfnote and Angelechy
    # games, ROLAD first and second, 100 games each. Score = share of games the newest model wins (50% = equal).
    pdir = os.path.join(work, 'panel')
    if not os.path.isdir(pdir):
        subprocess.run(['git', 'clone', '-q', '--depth', '1', '-b', 'ygoai-panel', 'https://github.com/whereisrachel/rolad-lab.git', pdir])
    panel = sorted(glob.glob(os.path.join(pdir, 'panel', '*.pt')))
    jobs = [(pm, o, s) for pm in panel for o in ('o_elfnote', 'o_angelechy') for s in (0, 1)]; score = collections.defaultdict(list)
    for i in range(0, len(jobs), n):
        ps = []
        for pm, o, s in jobs[i:i + n]:
            cmd = [sys.executable, os.path.join(PORT, 'h2h.py'), mp, pm, '--opp', o, '--rolad-seat', str(s), '--games', '100',
                   '--envs', '16', '--threads', '1', '--run', rd, '--seed', str(11 + s)]
            ps.append((pm, subprocess.Popen(cmd, env=dict(env, OMP_NUM_THREADS='1'), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)))
        for pm, pr in ps:
            mm = re.search(r'H2H (\{.*\})', pr.communicate()[0])
            if mm: j = json.loads(mm.group(1)); score[pm].append((j['A_score'], j['games']))
    if score:
        parts = [f"vs {os.path.basename(pm)[:-3]} {100 * sum(x * g for x, g in v) / max(1, sum(g for _, g in v)):.0f}%" for pm, v in sorted(score.items())]
        msg = f'ladder {model} ({step / 1e6:.1f}M), share of games won vs past bests (400 each): ' + ', '.join(parts)
    else:
        msg = 'ladder failed (no panel models?)'
    print(msg); hubc.log(a.who, msg)
