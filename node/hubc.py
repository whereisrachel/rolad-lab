# Client for the hub's shared AI store (/ygo routes). The hub address comes from the HUB_URL environment variable
# (a GitHub secret on the cloud machines); it is never printed or written anywhere.
import os, re, json, time, urllib.request
B = os.environ['HUB_URL'].rstrip('/') + '/ygo/'
def _rq(path, data=None, method=None, timeout=120):
    r = urllib.request.Request(B + path, data=data, method=method or ('POST' if data is not None else 'GET'))
    return urllib.request.urlopen(r, timeout=timeout)
def j(path, obj=None, timeout=60, tries=4):
    for k in range(tries):
        try:
            with _rq(path, None if obj is None else json.dumps(obj).encode(), timeout=timeout) as f: return json.loads(f.read() or b'{}')
        except Exception as e:
            if k == tries - 1: raise
            time.sleep(5 * (k + 1))
def put(name, fp, tries=4):
    for k in range(tries):
        try:
            with open(fp, 'rb') as f:
                r = urllib.request.Request(B + 'put/' + name, data=f, method='PUT', headers={'Content-Length': str(os.path.getsize(fp)), 'Content-Type': 'application/octet-stream'})
                with urllib.request.urlopen(r, timeout=600) as x: return json.loads(x.read())
        except Exception:
            if k == tries - 1: raise
            time.sleep(10 * (k + 1))
def get(name, fp, tries=4):
    for k in range(tries):
        try:
            tmp = fp + '.dl'
            with _rq('get/' + name, timeout=600) as f, open(tmp, 'wb') as o:
                while True:
                    b = f.read(1 << 20)
                    if not b: break
                    o.write(b)
            os.replace(tmp, fp); return True
        except Exception:
            if k == tries - 1: raise
            time.sleep(10 * (k + 1))
def ls(prefix=''): return j('list?prefix=' + prefix)
def lease(name, who, ttl_s, force=False, info=None): return j('lease', {'name': name, 'who': who, 'ttl': int(ttl_s * 1000), 'force': force, 'info': info})
def release(name, who): return j('lease', {'name': name, 'who': who, 'release': True})
def holder(name): return j('lease?name=' + name)
def log(who, msg):
    try: j('log', {'who': who, 'msg': msg}, tries=2)
    except Exception: pass
def delete(names): return j('del', {'names': list(names)})
STEP = re.compile(r'^(?:ck|model)-(\d+)-')
def newest(prefix):
    """newest model file by training step: names look like ck-000074153984-pc-1796374569.pt"""
    best = None
    for x in ls(prefix):
        m = STEP.match(x['name'])
        if m and (best is None or (int(m.group(1)), x['mtime']) > best[0]): best = ((int(m.group(1)), x['mtime']), x)
    return (best[1]['name'], best[0][0]) if best else (None, 0)
