"""Time-limited, operator-approved evaluator entry for two specific ARM helpers."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import time

EXPIRY = 1798761600
PUBLIC = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAICnD/PPTJWkBtkdrNwWDHM+2+Nq3s3+e/a1QiovZXzSS"
HOSTS = ("4416e2f49461b6c6b8b88ec2ccfe834d8e445ee72fe49ceced4d79c9b9d2e38e",
         "2d797addeb54c23cc124571f41eef76c89f70469d9db8921258adb9d27c5169e")
PEER = "9c3b03c8572eec2e14f9411e4129451059e3212a65da72950eb0e04c5e0e2abb"
RUNTIME = "a92a9190403047792a641a97451c989bc1466c25f5789bd1a530b0bd96228217"
ENGINE = "93269b7a2796bdb0a4ac5c85775fa9c0573fc8647c0330180a5c749aae57fc19"
BUILD = "a610e46d7b2697c6a3266c207476ea7f3e0b2a77a731e5476a5df391c19dd453"
PREFIX = "timeout 450 ~/rolad-panel/run "
OPTIONS = ('restrict,expiry-time="20270101000000Z",'
           'command="/usr/bin/python3 -I -B /home/ubuntu/rolad-panel/access-20261229.py"')


def require(condition):
    if not condition:
        raise ValueError("evaluator access refused")


def digest(text):
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def host():
    require(os.getuid()!=0 and Path.home()==Path("/home/ubuntu") and time.time()<EXPIRY)
    parts=Path("/etc/ssh/ssh_host_ed25519_key.pub").read_text().split()
    return HOSTS.index(digest(" ".join(parts[:2])))


def authorize(home):
    # Only append our fixed restricted entry. Never modify other keys or restore
    # a grant that the operator revoked.
    dest=home/"rolad-panel"
    ssh=home/".ssh"
    for path in (dest,ssh):
        require(path.is_dir() and not path.is_symlink() and
                path.stat().st_uid==os.getuid() and not path.stat().st_mode & 0o022)
    with (dest/"access.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        entry=dest/"access-20261229.py"
        code=Path(__file__).read_bytes()
        if not entry.exists():
            with entry.open("xb") as file:
                file.write(code)
        require(not entry.is_symlink() and entry.read_bytes()==code)
        key=(OPTIONS+" "+PUBLIC+" rolad-panel-until-20270101").encode("ascii")
        mark=dest/"grant-20261229"
        fd=os.open(ssh/"authorized_keys",os.O_RDWR|os.O_APPEND|os.O_NOFOLLOW)
        with os.fdopen(fd,"a+b") as keys:
            fcntl.flock(fd,fcntl.LOCK_EX)
            info=os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and
                    info.st_uid==os.getuid() and not info.st_mode & 0o022)
            keys.seek(0)
            old=keys.read()
            if key in old.splitlines():
                require(old.count(PUBLIC.encode())==1)
                mark.touch(exist_ok=True)
                return
            require(not mark.exists() and PUBLIC.encode() not in old and time.time()<EXPIRY)
            keys.write(b"\n"+key+b"\n")
            keys.flush()
            os.fsync(fd)
            mark.touch(exist_ok=False)


def install(probe):
    host()
    require(probe==dict(build=BUILD,runtime=RUNTIME,engine=ENGINE))
    authorize(Path.home())


def operation(cmd,which):
    if cmd==PREFIX+"identity":
        return ["identity"]
    if cmd==PREFIX+"evaluate "+RUNTIME+" "+ENGINE:
        return ["evaluate",RUNTIME,ENGINE]
    if which==1 and cmd.startswith(PREFIX+"verify-peer "):
        address=cmd[len(PREFIX+"verify-peer "):]
        require(digest(address)==PEER)
        return ["verify-peer",address]
    raise ValueError("invalid operation")


def serve():
    os.umask(0o077)
    action=operation(os.environ.get("SSH_ORIGINAL_COMMAND",""),host())
    if action[0]=="verify-peer":
        # Public host key only, no login. The peer address is fixed by its digest.
        data=subprocess.check_output(["/usr/bin/ssh-keyscan","-T","7","-t","ed25519",action[1]],
                                     stderr=subprocess.DEVNULL,timeout=12,text=True).split()
        require(len(data)==3 and data[0]==action[1] and digest(" ".join(data[1:]))==HOSTS[0])
        print(json.dumps(dict(peer=HOSTS[0])))
        return
    home=Path.home()
    dest=home/"rolad-panel"
    require(not (dest/"STOP").exists() and time.time()+455<EXPIRY)
    os.execve("/usr/bin/timeout",["timeout","-k","4","450",str(dest/"run"),*action],
              {"HOME":str(home),"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"})


if __name__=="__main__":
    try:
        serve()
    except Exception:
        raise SystemExit(1)
