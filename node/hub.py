# Talks to the shared YGO store through this server's local hub port (127.0.0.1:8090). No password is needed or seen here:
# the local hub forwards to the main hub itself.
import os, sys, json, urllib.request
B = os.environ.get('YGO_LOCAL', 'http://127.0.0.1:8090') + '/ygo/'
def req(path, data=None, method=None, raw=False, timeout=120):
    body = None if data is None else (data if isinstance(data, (bytes, bytearray)) else json.dumps(data).encode())
    r = urllib.request.Request(B + path, data=body, method=method or ('POST' if body is not None else 'GET'))
    with urllib.request.urlopen(r, timeout=timeout) as f: x = f.read()
    return x if raw else json.loads(x or b'{}')
def log(who, msg):
    try: req('log', {'who': who, 'msg': msg})
    except Exception: pass
if __name__ == '__main__':
    if sys.argv[1] == 'log': log(sys.argv[2], ' '.join(sys.argv[3:]))
