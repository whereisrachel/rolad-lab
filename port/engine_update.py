# Apply a waiting engine update (win\engine-update\*.pyd) before the engine is imported, so a fixed engine reaches the PC
# without restarting "Start GPU training.bat". Windows lets a loaded .pyd be renamed (not overwritten), so the old file is
# moved aside and the new one copied in; processes already running keep the old one until they restart. No-op elsewhere.
import os, sys, glob, shutil, time, subprocess

NAME = 'ygopro_ygoenv.cp312-win_amd64.pyd'


def apply(log=print):
    if os.name != 'nt':
        return False
    y = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # ...\ygoai
    upd = os.path.join(y, 'win', 'engine-update', NAME)
    dst = os.path.join(y, 'win', 'engine', 'ygoenv', 'ygopro', NAME)
    for f in glob.glob(dst + '.old-*'):   # leftovers from earlier updates, once nothing has them loaded
        try: os.remove(f)
        except OSError: pass
    if not os.path.exists(upd) or not os.path.exists(os.path.dirname(dst)):
        return False
    old = dst + '.old-%d' % int(time.time())
    try:
        if os.path.exists(dst):
            os.rename(dst, old)
        shutil.copy2(upd, dst + '.new')
        os.replace(dst + '.new', dst)
        # check the new engine loads in a separate process before anything relies on it; otherwise put the old one back
        chk = subprocess.run([sys.executable, '-c', 'import ygoenv.ygopro.ygopro_ygoenv as m; assert hasattr(m, "set_forced_hand")'],
                             capture_output=True, timeout=300)
        bc = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bugcheck.py')
        if chk.returncode == 0 and os.path.exists(bc):   # Dec 6: the new engine must also pass the bug check's fixed games
            bcr = subprocess.run([sys.executable, bc, '--run', os.path.join(y, 'win', 'run'), '--mode', 'quick', '--hub'],
                                 capture_output=True, timeout=900, cwd=os.path.join(y, 'win', 'run'))
            log('engine update bug check:', bcr.stdout.decode(errors='replace').strip()[-800:])
            if bcr.returncode not in (0, 1): chk = bcr   # the new engine crashed during the check: put the old one back
            # a FAIL result (exit 1) keeps the new engine: it is reported (posted to the hub log) for a fix
        if chk.returncode != 0:
            os.rename(dst, dst + '.bad-%d' % int(time.time()))
            if os.path.exists(old): os.rename(old, dst)
            os.makedirs(os.path.join(os.path.dirname(upd), 'failed'), exist_ok=True)
            os.replace(upd, os.path.join(os.path.dirname(upd), 'failed', NAME))
            log('engine update FAILED its checks - old engine kept:', (chk.stdout + chk.stderr).decode(errors='replace')[-600:])
            return False
        try: os.remove(upd)
        except OSError: pass
        log('engine updated from engine-update folder (load check passed)')
        return True
    except Exception as ex:
        if not os.path.exists(dst) and os.path.exists(old):
            try: os.rename(old, dst)
            except OSError: pass
        log('engine update not applied yet:', repr(ex)[:200])
        return False
