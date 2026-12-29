"""One bounded job over authenticated stdin/stdout. No network listener or model files."""
import contextlib
import os
from pathlib import Path
import sys
import tempfile


def runtime_id(pb):
    a = pb.a
    source = Path(os.environ["ROLAD_RUN"]).resolve()
    db = Path(sys.modules["ygoai.utils"].__file__).resolve().parents[1]/"assets/locale/en/cards.cdb"
    files = (pb.__file__, pb.games.__file__, pb.dm.__file__, a.__file__, __file__, a.PORT/"model.py")
    code = [(Path(f).name, a.digest(Path(f).read_bytes().replace(b"\r\n",b"\n"))) for f in files]
    scripts = [(f.name,a.hashfile(f)) for f in sorted((source/"script").glob("*.lua"),key=lambda f:f.name)]
    return a.fingerprint([code, scripts, a.hashfile(db), a.IDS, a.DECK])


def main():
    os.umask(0o077)
    reply = sys.stdout.buffer
    with contextlib.redirect_stdout(sys.stderr):
        import panel_batch as pb
        with tempfile.TemporaryDirectory() as scratch:
            pb.dm.register(pb.a, os.environ["ROLAD_RUN"], scratch)
            fingerprint = runtime_id(pb)
            if sys.argv[1:] == ["identity"]:
                reply.write(pb.a.canonical(dict(runtime=fingerprint, engine=pb.a.ENGINE)).encode())
                return
            pb.dm.check(sys.argv[1:] == ["evaluate",fingerprint,pb.a.ENGINE], "runtime drift")
            answer = pb.execute(sys.stdin.buffer, lambda:None, allow_private=True)
            pb.dm.check(len(answer) <= pb.MAX_REPLY, "reply too large")
            reply.write(answer)


if __name__ == "__main__":
    main()
