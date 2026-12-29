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
