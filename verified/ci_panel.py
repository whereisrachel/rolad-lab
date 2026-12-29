"""Public synthetic regression only. Never accepts a model path or private study data."""
from io import BytesIO
import json
import panel_batch as pb
from panel_batch import dm, games, a


def exercise(n, model, guard):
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
