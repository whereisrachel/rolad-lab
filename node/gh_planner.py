# Cloud planner (GitHub machine): runs the AI's own planner (search_worker.py) around the clock with the newest model from the
# hub store and uploads its training targets (shards) there for whichever trainer is running (PC by day, cloud by night).
import os, sys, time, glob, subprocess, argparse, re
sys.path.insert(0, os.path.dirname(__file__)); import hubc
p = argparse.ArgumentParser(); p.add_argument('--run', required=True); p.add_argument('--minutes', type=float, default=330); p.add_argument('--who', default='gh-planner')
p.add_argument('--parallel', type=int, default=4)
a = p.parse_args(); T0 = time.time(); WHO = a.who
RUN = os.path.abspath(a.run); CK = os.path.join(RUN, 'ck'); os.makedirs(os.path.join(CK, 'search'), exist_ok=True)
cur = None
def refresh_model():
    global cur
    name, step = hubc.newest('model-')
    if not name: name, step = hubc.newest('ck-')
    if not name or name == cur: return False
    hubc.get(name, os.path.join(CK, f'gpu_{int(time.time())}_{step / 1e6:.1f}M.pt')); cur = name
    for f in sorted(glob.glob(os.path.join(CK, 'gpu_*.pt')), key=os.path.getmtime)[:-2]: os.remove(f)
    return True
while not refresh_model():
    if time.time() - T0 > 600: print('no model in the store'); sys.exit(0)
    time.sleep(60)
port = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'port')
env = dict(os.environ); env.pop('HUB_URL', None)   # the planner itself never needs the hub
w = subprocess.Popen([sys.executable, os.path.join(port, 'search_worker.py'), '--deck', os.path.join(RUN, 'decks'), '--code-list', os.path.join(RUN, 'code_list_ours.txt'),
                      '--ckpt-dir', CK, '--device', 'cpu', '--parallel', str(a.parallel), '--seed', str((int(time.time() * 1000) + hash(WHO)) % 2**31)], cwd=RUN, env=env)
sent = set(); n_up = 0; last_model = time.time(); last_log = time.time()
def upload():
    global n_up
    for f in sorted(glob.glob(os.path.join(CK, 'search', 'shard_*.npz')), key=os.path.getmtime):
        if f in sent or time.time() - os.path.getmtime(f) < 5: continue
        ts = re.sub(r'\D', '', os.path.basename(f))[:13]
        try: hubc.put(f'shard-{ts}-{WHO}.npz', f); sent.add(f); n_up += 1; os.remove(f)
        except Exception as e: print('upload failed', repr(e)[:120])
while w.poll() is None and time.time() - T0 < a.minutes * 60:
    time.sleep(20)
    try:
        upload()
        if time.time() - last_model > 900: last_model = time.time(); refresh_model()
        if time.time() - last_log > 3600:
            last_log = time.time(); hubc.log(WHO, f'{n_up} shards uploaded so far, model {cur}')
    except Exception as e:
        print('sync error', repr(e)[:200])
w.terminate()
try: w.wait(60)
except Exception: w.kill()
upload(); hubc.log(WHO, f'planner finished: {n_up} shards uploaded, model {cur}')
