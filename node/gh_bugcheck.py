# Cloud bug check (Dec 6), every 3 h: the full bugcheck.py (input audit vs the engine's own menus, fingerprints, hidden info,
# option cap, engine errors) on the cloud engine, plus the newest model and the newest recorded examples from every source.
# Posts one BUGCHECK PASS/FAIL line to the hub log; the 3-hourly health check reads it.
import os, sys, glob, subprocess, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubc
p = argparse.ArgumentParser(); p.add_argument('--rt', required=True); p.add_argument('--games', type=int, default=150)
a = p.parse_args()
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PORT = os.path.join(HERE, 'port')
work = os.path.abspath('bc-work'); os.makedirs(work, exist_ok=True)
args = []
model, step = hubc.newest('model-')
if model:
    hubc.get(model, os.path.join(work, model)); args += ['--model', os.path.join(work, model)]
names = [x['name'] for x in hubc.ls('shard-')]
pick = [n for n in names if n.endswith('-pc.npz')][-4:] + [n for n in names if '-gh-' in n][-6:] + [x['name'] for x in hubc.ls('demo-')][-2:]
files = []
for n in pick:
    fp = os.path.join(work, n); hubc.get(n, fp); files.append(fp)
if files: args += ['--shards'] + files
cmd = [sys.executable, os.path.join(PORT, 'bugcheck.py'), '--run', os.path.join(os.path.abspath(a.rt), 'run'), '--mode', 'full',
       '--audit-games', str(a.games), '--who', 'cloud'] + args
r = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, OMP_NUM_THREADS='2'))
line = [l for l in r.stdout.splitlines() if l.startswith('BUGCHECK')]
line = line[-1] if line else f'BUGCHECK FAIL (full, cloud): the check itself crashed (exit {r.returncode}): {(r.stderr or r.stdout)[-400:]}'
print(line); print(r.stderr[-2000:])
hubc.log('gh-bugcheck', line[:1500])
sys.exit(0 if line.startswith('BUGCHECK PASS') else 1)
