"""Public synthetic regression only. Never accepts a model path or private study data."""
from io import BytesIO
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import panel_batch as pb
from panel_batch import dm, games, a


def exercise(n, model, guard):
    if n == 0:
        check_install()
    arm = dm.ARMS[n % len(dm.ARMS)]
    q, data = pb.pack([model]*3, "ci-panel", arm, [n], 217, "synthetic")
    reply = pb.execute(BytesIO(data), guard)
    rows, = pb.verify(q, reply, guard)
    jobs = pb.jobs_for("ci-panel", arm, n)
    direct = games.play(jobs, model, [model, model], False, 217, guard)
    dm.check(rows == [g.record for g in direct], "round trip changed model decisions")
    broken = json.loads(reply)
    broken["rows"][0][0]["win"] ^= 1
    for request, output in [(dict(q, binding="wrong"),reply),
                            (q, a.canonical(broken).encode())]:
        try:
            pb.verify(request, output, guard)
        except (ValueError, RuntimeError, AssertionError):
            continue
        raise AssertionError("accepted changed evidence")


def check_install():
    import stage_panel
    import panel_access as access
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        cache = home/"cache"
        (cache/"env/bin").mkdir(parents=True)
        (cache/"code").mkdir()
        (cache/"env/bin/python").symlink_to(sys.executable)
        (cache/"code/port").symlink_to(a.PORT)
        (cache/"rt").symlink_to(Path(os.environ["ROLAD_RUN"]).resolve().parent)
        source = Path(__file__).resolve().parent
        info = stage_panel.install(source,cache,home)
        dm.check(info["engine"]==a.ENGINE and info==stage_panel.install(source,cache,home),
                 "bad helper installation")
        result = subprocess.run([home/"rolad-panel/run","identity"],capture_output=True,
                                timeout=90,check=True,env=dict(os.environ,HOME=str(home)))
        dm.check(json.loads(result.stdout)=={k:info[k] for k in ("engine","runtime")},
                 "unexpected endpoint identity")
        ssh=home/".ssh"
        ssh.mkdir(mode=0o700)
        keys=ssh/"authorized_keys"
        original=b"# existing entry"
        keys.write_bytes(original)
        keys.chmod(0o600)
        from unittest.mock import patch
        with patch.object(access.time,"time",return_value=access.EXPIRY-60):
            access.authorize(home)
            access.authorize(home)
        lines=keys.read_bytes().splitlines()
        dm.check(len(lines)==2 and lines[0]==original and
                 lines[1].startswith(b'restrict,expiry-time="20270101000000Z",command="') and
                 lines[1].count(access.PUBLIC.encode())==1,"bad key restrictions")
        keys.write_bytes(original)
        try:
            access.authorize(home)
        except ValueError:
            pass
        dm.check(keys.read_bytes()==original,"revoked key restored")
        identity=access.PREFIX+"identity"
        evaluate=access.PREFIX+"evaluate "+access.RUNTIME+" "+access.ENGINE
        dm.check(access.operation(identity,1)==["identity"] and
                 access.operation(evaluate,0)==["evaluate",access.RUNTIME,access.ENGINE],"bad command")
        for cmd in ("", "bash", identity+" extra", evaluate+"\n",access.PREFIX+"verify-peer localhost"):
            try:
                access.operation(cmd,1)
            except ValueError:
                continue
            raise AssertionError("unexpected command accepted")
