# Demonstrations for the ROLAD AI (Dec 6): the old lab's engine-tested turn-1 lines, replayed inside the AI's engine.
#   align  - work out, for a slice of the lab lines, the engine moves that reproduce each line; upload the result
#            (dscript-<slice>of<n>.jsonl) to the hub. Model-independent; done once.
#   record - replay the aligned lines with the newest model alongside (so each example carries the model's own memory) and
#            upload demo shards (demo-<ms>-<who>.npz) for the trainers; the hub keeps the newest --keep of them.
import os, sys, json, glob, time, argparse, subprocess, random, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubc

p = argparse.ArgumentParser()
p.add_argument('mode', choices=['align', 'record'])
p.add_argument('--rt', required=True, help='unpacked runtime package (run/, ygo-agent/)')
p.add_argument('--data', required=True, help='unpacked lab lines package (lines/, cdb/)')
p.add_argument('--slice', type=int, default=0); p.add_argument('--of', type=int, default=1)
p.add_argument('--who', default='gh-demos')
p.add_argument('--lines-per-run', type=int, default=1500, help='record: lines replayed per run (random sample)')
p.add_argument('--keep', type=int, default=40, help='record: demo shards kept on the hub')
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
