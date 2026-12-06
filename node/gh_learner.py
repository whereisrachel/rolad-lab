# Cloud trainer (GitHub machine): keeps training the shared model while the PC is off.
#  - only one trainer at a time: the hub lease "learner" (the PC takes it over whenever it starts)
#  - starts from the newest model in the hub store, uploads every save, stops cleanly (save + upload) if the PC takes over
import os, sys, time, glob, re, subprocess, signal, argparse
sys.path.insert(0, os.path.dirname(__file__)); import hubc
p = argparse.ArgumentParser(); p.add_argument('--run', required=True); p.add_argument('--minutes', type=float, default=330); p.add_argument('--who', default='github')
p.add_argument('--envs', type=int, default=48); p.add_argument('--lease', default='learner')
a = p.parse_args(); T0 = time.time(); WHO = a.who
RUN = os.path.abspath(a.run); CK = os.path.join(RUN, 'ck'); os.makedirs(os.path.join(CK, 'search'), exist_ok=True)
L = hubc.lease(a.lease, WHO, 20 * 60, info={'kind': 'github', 'since': int(T0)})
if not L.get('ok'):
    print('lease held by', L.get('holder'), '- nothing to do'); sys.exit(0)
name, step = hubc.newest('ck-')
if not name:
    hubc.log(WHO, 'no model in the store yet - waiting for the PC to upload one'); hubc.release(a.lease, WHO); sys.exit(0)
hubc.get(name, os.path.join(CK, f'gpu_{int(time.time())}_{step / 1e6:.1f}M.pt'))
have = set()
def pull_shards(n=150):
    xs = [x for x in hubc.ls('shard-') if x['name'] not in have][-n:]
    for x in xs:
        try: hubc.get(x['name'], os.path.join(CK, 'search', 'shard_' + x['name'][6:].replace('.npz', '') + '.npz')); have.add(x['name'])
        except Exception: pass
    loc = sorted(glob.glob(os.path.join(CK, 'search', 'shard_*.npz')), key=os.path.getmtime)
    for f in loc[:-400]: os.remove(f)
    # demonstrations (the lab's tested lines replayed in this engine): newest 40 from the hub
    dd = os.path.join(CK, 'demos'); os.makedirs(dd, exist_ok=True)
    for x in hubc.ls('demo-')[-40:]:
        fp = os.path.join(dd, 'demo_' + x['name'][5:])
        if not os.path.exists(fp):
            try: hubc.get(x['name'], fp)
            except Exception: pass
    for f in sorted(glob.glob(os.path.join(dd, 'demo_*.npz')))[:-60]: os.remove(f)
pull_shards()
cpu = next((l.split(':', 1)[1].strip() for l in open('/proc/cpuinfo') if l.startswith('model name')), '?')
hubc.log(WHO, f'cloud trainer started from {name} ({step / 1e6:.1f}M moves), {len(have)} planner shards, {os.cpu_count()} x {cpu}')
port = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'port')
cmd = [sys.executable, os.path.join(port, 'train.py'), '--deck', os.path.join(RUN, 'decks'), '--code-list', os.path.join(RUN, 'code_list_ours.txt'), '--ckpt-dir', CK,
       '--resume', '--device', 'cpu', '--num-envs', str(a.envs), '--num-steps', '128', '--num-minibatches', '16', '--focus-deck', 'final-br', '--ent-coef', '0.03',
       '--sil-coef', '1.0', '--bc-coef', '1.0', '--bc-batches', '1', '--save-every', '250000', '--eval-every', '0', '--self-update', '0', '--cloud-sync', '0', '--torch-threads', str(os.cpu_count() or 4), '--seed', str(int(T0) % 100000),
       '--max-minutes', str(max(10, a.minutes - (time.time() - T0) / 60 - 10))]
tr = subprocess.Popen(cmd, cwd=RUN)
uploaded = set(glob.glob(os.path.join(CK, 'gpu_*.pt'))); last_shards = time.time(); last_log = 0; handed = False
def upload_new(final=False):
    for f in sorted(glob.glob(os.path.join(CK, 'gpu_*.pt')), key=os.path.getmtime):
        if f in uploaded: continue
        if not final and time.time() - os.path.getmtime(f) < 20: continue   # still being written (the trainer is running)
        import torch; ck = torch.load(f, map_location='cpu', weights_only=False); st = int(ck.get('global_step', 0))
        nm = f'ck-{st:012d}-gh-{int(time.time())}.pt'; hubc.put(nm, f)
        mf = f + '.model'; torch.save({'model': ck['model'], 'global_step': st}, mf); hubc.put(f'model-{st:012d}-gh.pt', mf); os.remove(mf)
        uploaded.add(f); hubc.log(WHO, f'uploaded {nm}')
        prune()
def prune():
    xs = hubc.ls('ck-'); xs.sort(key=lambda x: int(hubc.STEP.match(x['name']).group(1)) if hubc.STEP.match(x['name']) else 0)
    old = [x['name'] for x in xs[:-4]]; ms = hubc.ls('model-'); ms.sort(key=lambda x: x['mtime']); old += [x['name'] for x in ms[:-4]]
    sh = hubc.ls('shard-'); old += [x['name'] for x in sh[:-1500]]
    if old: hubc.delete(old)
while tr.poll() is None:
    time.sleep(30)
    try:
        r = hubc.lease(a.lease, WHO, 20 * 60, info={'kind': 'github', 'since': int(T0)})
        if not r.get('ok') and not handed:
            handed = True; hubc.log(WHO, f'{r.get("holder")} took over the training - saving and handing over'); tr.send_signal(signal.SIGTERM)
        upload_new()
        if time.time() - last_shards > 300: pull_shards(60); last_shards = time.time()
        if time.time() - last_log > 1800:
            last_log = time.time(); ln = [l for l in open(os.path.join(CK, 'train-gpu.log')).read().splitlines() if 'global_step' in l][-1:]
            if ln: hubc.log(WHO, ln[0][20:200])
    except Exception as e:
        print('sync error', repr(e)[:200])
time.sleep(2); upload_new(final=True)   # the trainer has exited, so its last save is complete: upload it for the PC
hubc.log(WHO, f'cloud trainer finished (exit {tr.returncode})' + (' - handed over' if handed else ''))
if not handed: hubc.release(a.lease, WHO)
