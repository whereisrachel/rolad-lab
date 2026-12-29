"""Install the one-shot evaluator using only the existing helper runtime."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

FILES = ("arena.py","deck_games.py","deck_matrix.py","panel_batch.py","panel_endpoint.py")

RUN = b"""#!/bin/sh
set -eu
umask 077
ulimit -c 0
cd "$HOME/rolad-panel"
unset PYTHONHOME PYTHONSTARTUP
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONNOUSERSITE=1
export CUDA_VISIBLE_DEVICES="" HIP_VISIBLE_DEVICES=""
export ROLAD_PORT="$PWD/runtime/code/port" ROLAD_RUN="$PWD/runtime/rt/run"
export PYTHONPATH="$PWD/runtime/rt/ygo-agent:$PWD/runtime/rt/ygo-agent/ygoenv"
exec "$PWD/runtime/env/bin/python" -B -s "$PWD/verified/panel_endpoint.py" "$@"
"""


def install(source, cache, home):
    source, cache, home = map(Path,(source,cache,home))
    dest = home/"rolad-panel"
    blobs = {k:(source/k).read_bytes().replace(b"\r\n",b"\n") for k in FILES}
    build = hashlib.sha256(RUN+b"".join(blobs.values())).hexdigest()
    with (cache/"panel-install.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if not dest.exists():
            with tempfile.TemporaryDirectory(dir=home) as tmp:
                stage = Path(tmp)/"release"
                (stage/"verified").mkdir(parents=True,mode=0o700)
                stage.chmod(0o700)
                for name,payload in blobs.items():
                    (stage/"verified"/name).write_bytes(payload)
                (stage/"runtime").symlink_to(cache.resolve(),target_is_directory=True)
                (stage/"run").write_bytes(RUN)
                (stage/"run").chmod(0o700)
                (stage/"build").write_text(build)
                stage.rename(dest)
        if (dest.is_symlink() or (dest/"build").read_text()!=build or
                (dest/"runtime").resolve()!=cache.resolve() or (dest/"run").read_bytes()!=RUN or
                any((dest/"verified"/name).read_bytes()!=data for name,data in blobs.items())):
            raise ValueError("existing installation differs")
        record = dest/"identity.json"
        if not record.exists():
            proc = subprocess.run([dest/"run","identity"],env=dict(os.environ,HOME=str(home)),
                                  stdin=subprocess.DEVNULL,capture_output=True,timeout=90,check=True)
            ident = json.loads(proc.stdout)
            if set(ident)!={"runtime","engine"} or any(len(bytes.fromhex(x))!=32 for x in ident.values()):
                raise ValueError("invalid runtime identity")
            stamp = dest/"identity.tmp"
            stamp.write_text(json.dumps(dict(build=build,**ident)))
            stamp.replace(record)
        return json.loads(record.read_text())


def status():
    try:
        return install(Path(__file__).resolve().parent/"panel",
                       Path(os.environ["ROLAD_RUN"]).resolve().parents[1],Path.home())
    except Exception as exc:
        # Report a bounded error class only. Existing advisory jobs must keep working.
        return {"error":type(exc).__name__}
