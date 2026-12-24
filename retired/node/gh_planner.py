# Cloud planner (GitHub machine): runs the AI's own planner (search_worker.py) around the clock with the newest model from the
# hub store and uploads its training targets (shards) there for whichever trainer is running (PC by day, cloud by night).
import os, sys, time, glob, subprocess, argparse, re
sys.path.insert(0, os.path.dirname(__file__)); import hubc
p = argparse.ArgumentParser(); p.add_argument('--run', required=True); p.add_argument('--minutes', type=float, default=330); p.add_argument('--who', default='gh-planner')
p.add_argument('--parallel', type=int, default=4); p.add_argument('--traj-rounds', type=int, default=4, help='whole-turn tries per deal = rounds x (k+extra+1) (Dec 9: 4 x 10 = 40 tries; Dec 5: 4 x 7 = 28)')
# Dec 9 (Belal: deeper planning): 6 top + 3 random candidates per decision (was 4 + 2); 32 machines make more games than the PC takes in, so spend it on better ones
p.add_argument('--k', type=int, default=6); p.add_argument('--extra', type=int, default=3)
p.add_argument('--flex', type=int, default=0, help='1 = this machine also becomes the cloud trainer whenever nobody holds the training lease (PC off)')
a = p.parse_args(); T0 = time.time(); WHO = a.who


def late_start_min():
    # Dec 19 (Belal: more capacity, nothing sacrificed): a planner job that starts late (slots busy with the strong tests)
    # runs that much shorter, so all 32 end together and the next round isn't held up by a ragged tail of idle slots.
    try:
        import json, urllib.request, datetime
        tok, rid, repo = os.environ.get('GH_TOKEN'), os.environ.get('GITHUB_RUN_ID'), os.environ.get('GITHUB_REPOSITORY')
        if not (tok and rid and repo): return 0.0
        rq = urllib.request.Request(f'https://api.github.com/repos/{repo}/actions/runs/{rid}/jobs?per_page=100',
                                    headers={'Authorization': 'Bearer ' + tok, 'Accept': 'application/vnd.github+json'})
        jobs = json.load(urllib.request.urlopen(rq, timeout=20))['jobs']
        ts = lambda x: datetime.datetime.fromisoformat(x.replace('Z', '+00:00')).timestamp()
        st = [ts(j['started_at']) for j in jobs if j.get('started_at') and j['name'].startswith('plan')]
        m = re.search(r'(\d+)$', a.who); me = [ts(j['started_at']) for j in jobs if m and j['name'] == f'plan ({m.group(1)})' and j.get('started_at')]
        if not st or not me: return 0.0
        return max(0.0, (me[0] - min(st)) / 60)
    except Exception as e:
        print('late-start check skipped:', e); return 0.0
_late = late_start_min()
if _late > 2:
    a.minutes -= _late; print(f'started {_late:.0f} min after the round: running {a.minutes:.0f} min so the round ends on time')
    if a.minutes < 20: print('too little time left in this round'); sys.exit(0)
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
def start_planner():
    return subprocess.Popen([sys.executable, os.path.join(port, 'search_worker.py'), '--deck', os.path.join(RUN, 'decks'), '--code-list', os.path.join(RUN, 'code_list_ours.txt'),
                             '--ckpt-dir', CK, '--device', 'cpu', '--parallel', str(a.parallel), '--traj-rounds', str(a.traj_rounds), '--k', str(a.k), '--extra', str(a.extra), '--seed', str((int(time.time() * 1000) + hash(WHO)) % 2**31)], cwd=RUN, env=env, start_new_session=True)
def stop_planner(p):
    """stop the planner and its worker process (the whole process group), so a trainer on this machine gets every core"""
    import signal
    for sg, wait in ((signal.SIGTERM, 60), (signal.SIGKILL, 10)):
        try: os.killpg(p.pid, sg)
        except Exception: pass
        try: p.wait(wait); time.sleep(2); break
        except Exception: pass
    subprocess.call(['pkill', '-9', '-f', 'search_worker.py'])   # belt and braces: nothing may keep planning next to the trainer
w = start_planner(); last_lease_check = 0
def lease_free():
    h = hubc.holder('learner'); return not h or h.get('until', 0) / 1000 < time.time()
sent = set(); n_up = 0; last_model = time.time(); last_log = time.time()
def upload():
    global n_up
    for f in sorted(glob.glob(os.path.join(CK, 'search', 'shard_*.npz')), key=os.path.getmtime):
        if f in sent or time.time() - os.path.getmtime(f) < 5: continue
        ts = re.sub(r'\D', '', os.path.basename(f))[:13]
        try: hubc.put(f'shard-{ts}-{WHO}.npz', f); sent.add(f); n_up += 1; os.remove(f)
        except Exception as e: print('upload failed', repr(e)[:120])
while time.time() - T0 < a.minutes * 60:
    time.sleep(20)
    if w.poll() is not None: w = start_planner()   # planner crashed: restart it
    try:
        upload()
        if a.flex and time.time() - last_lease_check > 120:
            last_lease_check = time.time()
            if lease_free() and a.minutes * 60 - (time.time() - T0) > 40 * 60:   # nobody trains (PC off): this machine trains until the PC is back
                stop_planner(w)
                upload(); left = a.minutes - (time.time() - T0) / 60
                for f in glob.glob(os.path.join(CK, 'gpu_*.pt')): os.remove(f)
                hubc.log(WHO, 'nobody is training: this machine switches to cloud trainer')
                subprocess.call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gh_learner.py'), '--run', RUN, '--minutes', str(left - 3), '--who', WHO.replace('planner', 'learner')])
                for f in glob.glob(os.path.join(CK, 'gpu_*.pt')): os.remove(f)
                sent.update(glob.glob(os.path.join(CK, 'search', 'shard_*.npz')))   # the trainer's downloaded shards are not ours to upload
                cur = None; refresh_model(); w = start_planner()
        if time.time() - last_model > 900: last_model = time.time(); refresh_model()
        if time.time() - last_log > 3600:
            last_log = time.time(); hubc.log(WHO, f'{n_up} shards uploaded so far, model {cur}')
    except Exception as e:
        print('sync error', repr(e)[:200])
stop_planner(w)
upload(); hubc.log(WHO, f'planner finished: {n_up} shards uploaded, model {cur}')
