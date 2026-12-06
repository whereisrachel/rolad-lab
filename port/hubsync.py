# PC <-> cloud sync for the ROLAD AI (Dec 4). Uses the lab's own hub address from data\hub.json (never printed or logged).
#  - before training: takes the hub lease "learner" (a cloud trainer then saves, uploads and stops), waits up to 4 min for its
#    hand-over, and starts from the newest model (PC's own or the cloud's, whichever has more training)
#  - while training: renews the lease, uploads every save, uploads this PC's planner shards and pulls the cloud planners' shards
# If the hub can't be reached, training simply runs as before.
import os, re, json, time, glob, threading, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.normpath(os.path.join(HERE, '..', '..', '..', 'data', 'hub.json'))
STEP = re.compile(r'^(?:ck|model)-(\d+)-')
WHO = 'pc'
class Hub:
    def __init__(self, logf):
        self.log_local = logf; self.B = None
        try: self.B = json.load(open(CFG))['url'].rstrip('/') + '/ygo/'
        except Exception: self.log_local('cloud sync off (no hub address in data\\hub.json)')
    def ok(self): return self.B is not None
    def _rq(self, path, data=None, method=None, timeout=120, headers=None):
        return urllib.request.urlopen(urllib.request.Request(self.B + path, data=data, method=method or ('POST' if data is not None else 'GET'), headers=headers or {}), timeout=timeout)
    def j(self, path, obj=None, timeout=60):
        with self._rq(path, None if obj is None else json.dumps(obj).encode(), timeout=timeout) as f: return json.loads(f.read() or b'{}')
    def put(self, name, fp):
        with open(fp, 'rb') as f:
            with self._rq('put/' + name, f, 'PUT', 900, {'Content-Length': str(os.path.getsize(fp)), 'Content-Type': 'application/octet-stream'}) as x: return json.loads(x.read())
    def get(self, name, fp):
        tmp = fp + '.dl'
        with self._rq('get/' + name, timeout=900) as f, open(tmp, 'wb') as o:
            while True:
                b = f.read(1 << 20)
                if not b: break
                o.write(b)
        os.replace(tmp, fp)
    def ls(self, prefix): return self.j('list?prefix=' + prefix)
    def log(self, msg):
        try: self.j('log', {'who': WHO, 'msg': msg})
        except Exception: pass
    def newest(self, prefix):
        best = None
        for x in self.ls(prefix):
            m = STEP.match(x['name'])
            if m and (best is None or (int(m.group(1)), x['mtime']) > best[0]): best = ((int(m.group(1)), x['mtime']), x)
        return (best[1]['name'], best[0][0], best[1]['mtime']) if best else (None, 0, 0)

def local_step(path):
    m = re.search(r'_(\d+(?:\.\d+)?)M\.pt$', os.path.basename(path)); return int(float(m.group(1)) * 1e6) if m else 0

def before_resume(ckpt_dir, logf):
    """take over training from any cloud trainer and make the newest model the one training resumes from"""
    h = Hub(logf)
    if not h.ok(): return None
    try:
        cur = h.j('lease?name=learner'); t_take = time.time() * 1000
        h.j('lease', {'name': 'learner', 'who': WHO, 'ttl': 25 * 60 * 1000, 'force': True, 'info': {'kind': 'pc', 'since': int(time.time())}})
        if cur and cur.get('who', '').startswith('gh') and cur.get('until', 0) > t_take:
            logf(f'a cloud trainer was running: waiting up to 4 min for its last save')
            t_end = time.time() + 240
            while time.time() < t_end:
                n, s, mt = h.newest('ck-')
                if n and '-gh-' in n and mt >= t_take - 5000: break
                time.sleep(15)
        n, s, mt = h.newest('ck-')
        loc = sorted(glob.glob(os.path.join(ckpt_dir, 'gpu_*.pt')), key=os.path.getmtime)
        ls_ = max([local_step(f) for f in loc] or [0])
        if n and s > ls_ + 100_000:
            dst = os.path.join(ckpt_dir, f'gpu_{int(time.time())}_{s / 1e6:.1f}M.pt'); h.get(n, dst)
            logf(f'cloud model {n} has more training ({s / 1e6:.1f}M vs {ls_ / 1e6:.1f}M here): continuing from it'); h.log(f'PC took over from {n}')
        else:
            h.log(f'PC trainer started from its own save ({ls_ / 1e6:.1f}M; cloud newest {s / 1e6:.1f}M)')
    except Exception as e:
        logf('cloud sync: hub not reachable now (' + type(e).__name__ + '), training locally')
    return h

def alive(pid):
    """is the trainer still running? (os.kill(pid, 0) would terminate it on Windows, so ask the OS properly)"""
    if os.name == 'nt':
        import ctypes
        k = ctypes.windll.kernel32; h = k.OpenProcess(0x1000, False, pid)
        if not h: return False
        code = ctypes.c_ulong(); k.GetExitCodeProcess(h, ctypes.byref(code)); k.CloseHandle(h); return code.value == 259
    try: os.kill(pid, 0); return True
    except OSError: return False

def loop(ckpt_dir, parent):
    """runs as its own process next to the trainer (a thread inside the trainer slowed training through Python's lock):
    renews the lease, uploads new saves (weights every save, full save every 2nd), uploads this PC's planner shards and pulls
    the cloud planners' shards. Ends when the trainer ends."""
    logf = lambda *a: None
    h = Hub(logf)
    if not h.ok(): return
    ck = ckpt_dir; sent = set(glob.glob(os.path.join(ck, 'search', 'shard_*.npz'))); have = set()
    done = set(glob.glob(os.path.join(ck, 'gpu_*.pt'))); n_saves = 0
    last_lease = last_pull = last_push = 0
    while alive(parent):
        try:
            if time.time() - last_lease > 300:
                h.j('lease', {'name': 'learner', 'who': WHO, 'ttl': 25 * 60 * 1000, 'force': True, 'info': {'kind': 'pc'}}); last_lease = time.time()
            new = [f for f in sorted(glob.glob(os.path.join(ck, 'gpu_*.pt')), key=os.path.getmtime) if f not in done and time.time() - os.path.getmtime(f) > 30]
            if new:
                f = new[-1]; done.update(new); n_saves += 1; import torch
                c = torch.load(f, map_location='cpu', weights_only=False); step = int(c.get('global_step', local_step(f)))
                mf = os.path.join(ck, 'upload.model.tmp'); torch.save({'model': c['model'], 'global_step': step}, mf); del c
                h.put(f'model-{step:012d}-pc.pt', mf); os.remove(mf)
                h.put(f'ck-{step:012d}-pc-{int(time.time())}.pt', f)   # every save, so a night trainer never starts from an older one
                prune(h)
            if time.time() - last_push > 120:
                last_push = time.time()
                for f in sorted(glob.glob(os.path.join(ck, 'search', 'shard_*.npz')), key=os.path.getmtime)[-20:]:
                    b = os.path.basename(f)
                    if f in sent or '-' in b or time.time() - os.path.getmtime(f) < 5: continue
                    h.put('shard-' + re.sub(r'\D', '', b)[:13] + '-pc.npz', f); sent.add(f)
            if time.time() - last_pull > 600:
                last_pull = time.time(); mine = {os.path.basename(f) for f in glob.glob(os.path.join(ck, 'search', 'shard_*.npz'))}
                for x in [x for x in h.ls('shard-') if not x['name'].endswith('-pc.npz') and x['name'] not in have][-80:]:
                    loc = 'shard_' + x['name'][6:]
                    if loc not in mine:
                        fp = os.path.join(ck, 'search', loc); h.get(x['name'], fp); sent.add(fp)
                    have.add(x['name'])
                # demonstrations (lab lines replayed in this engine), made in the cloud every few hours: keep the newest 60
                dd = os.path.join(ck, 'demos'); os.makedirs(dd, exist_ok=True); mine = {os.path.basename(f) for f in glob.glob(os.path.join(dd, 'demo_*.npz'))}
                for x in h.ls('demo-')[-40:]:
                    loc = 'demo_' + x['name'][5:]
                    if loc not in mine: h.get(x['name'], os.path.join(dd, loc))
                for f in sorted(glob.glob(os.path.join(dd, 'demo_*.npz')))[:-60]:
                    try: os.remove(f)
                    except OSError: pass
        except Exception:
            pass
        time.sleep(20)

def prune(h):
    xs = h.ls('ck-'); xs.sort(key=lambda x: int(STEP.match(x['name']).group(1)) if STEP.match(x['name']) else 0)
    old = [x['name'] for x in xs[:-4]]; ms = h.ls('model-'); ms.sort(key=lambda x: x['mtime']); old += [x['name'] for x in ms[:-4]]
    sh = h.ls('shard-'); old += [x['name'] for x in sh[:-1500]]
    if old: h.j('del', {'names': old})

def start_process(ckpt_dir):
    import subprocess, sys
    kw = {'creationflags': 0x00004000 | 0x08000000} if os.name == 'nt' else {}   # below-normal priority, no console window
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), 'loop', os.path.abspath(ckpt_dir), str(os.getpid())], **kw)

if __name__ == '__main__':
    import sys
    if len(sys.argv) >= 4 and sys.argv[1] == 'loop': loop(sys.argv[2], int(sys.argv[3]))
