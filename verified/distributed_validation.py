"""Native regression shards. Public inputs only, no specialist checkpoints."""
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import time
import arena as a
import deck_matrix as dm
import deck_games as games
import proficiency_rules as rules
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"testing/arm"))
import research

# One independent reconstruction per CPU research shard. Role reflects which
# side is perturbed in the public test. Never publish private decisions.
ROLES="OTOT"+"TOTO"+"OTOT"+"TTOO"
SUITE="public-replay-v1"
WIDTH=len(ROLES)


def spec(n):
    dm.check(type(n) is int and 0<=n<WIDTH,"invalid validation shard")
    return 776+n,{"T":"tactics","O":"opponent"}[ROLES[n]]


def test_jobs(n):
    jobs=[]
    for j in range(8):
        arm=dm.ARMS[(n*8+j)%len(dm.ARMS)]
        foe=dm.FOES[0 if j<4 else (n+j)%5]
        seat=int(j<6)
        m=a.Match(foe,seat,"trial-"+arm)
        i=8*n+j
        w=dm.order(SUITE,foe,seat,i,a.DECK[foe],a.DECK[m.focus])
        # Include the natural scenarios and specific decision opportunities.
        if j<4:
            code=rules.CARDS[arm][-1]
            w=rules.opening(w,seat,code,i)
        jobs.append((m,w,i))
    return jobs


def validate(n,pilot,guard):
    idx,role=spec(n)
    guard()
    start=time.monotonic()
    probes=[research.probe(pilot,role,idx,j) for j in range(4)]
    split=time.monotonic()
    jobs=test_jobs(n)
    runs=games.play(jobs,pilot.model,[pilot.model],False,1955,guard)
    rows=[r.record for r in runs]
    dm.check(len(rows)==8 and all(r["deal"]==a.fingerprint(w) and r["i"]==i
             for r,(_,w,i) in zip(rows,jobs,strict=True)),"incomplete replay")
    dm.check(len({x["deal"] for x in probes+rows})==12 and a.core.engine_errors()==0,"engine error")
    return dict(suite=SUITE,fixture=pilot.id,shard=n,index=idx,role=role,
        oracle=[a.fingerprint(p) for p in probes],oracle_games=sum(len(x["games"]) for x in probes),
        deals=[r["deal"] for r in rows],decks=[a.fingerprint(r) for r in rows],
        moves=sum(len(r.acts) for r in runs)+sum(g["moves"] for x in probes for g in x["games"]),
        oracle_s=round(split-start,4),deck_s=round(time.monotonic()-split,4))


def run(indices,guard,emit):
    path=Path(os.environ["RESEARCH_FIXTURE"]).resolve()
    dm.check(a.hashfile(path)==research.FIXTURE,"wrong public fixture")
    with tempfile.TemporaryDirectory() as td:
        guard()
        dm.register(a,os.environ["ROLAD_RUN"],td)
        pilot=a.Policy(path)
        pilot.model.requires_grad_(False)
        for n in indices:
            emit(validate(n,pilot,guard))
            a.POOL.clear()
            if os.environ.get("GITHUB_ACTIONS") == "true":
                import ci_panel  # exercise the standalone helper installation as well
                ci_panel.exercise(n,pilot.model,guard)
                # Separate native initialization. No private weights or trial receipts.
                result=subprocess.run([sys.executable,"-B",Path(__file__).with_name("handtrap_matrix.py"),
                    str(n),"ci"],stdout=subprocess.PIPE,text=True,timeout=475,check=True)
                receipt,=[x[10:] for x in result.stdout.splitlines() if x.startswith("HANDTRAPS ")]
                proof=json.loads(receipt)
                dm.check(proof["index"]==n and proof["credit"]==0 and proof["platform"]=="ci" and
                         proof["engine"]==a.ENGINE and set(proof["counts"])==set("ABCDE") and
                         all(total==20 and 0<=legal<=held<=20 for total,held,legal in proof["counts"].values()),
                         "incomplete hand-trap check")
                print("HANDTRAPS "+receipt,flush=True)
                test=subprocess.run([sys.executable,"-B",Path(__file__).with_name("ci_timing.py"),
                    str(n)],stdout=subprocess.PIPE,text=True,timeout=225,check=True)
                token,=[line[9:] for line in test.stdout.splitlines() if line.startswith("RECOVERY ")]
                audit=json.loads(token)
                dm.check(audit["index"]==n and audit["engine"]==a.ENGINE and audit["credit"]==0
                         and audit["deals"]==15 and audit["drift"]==0
                         and 0<=audit["recovered"]<=audit["tested"]<=audit["losses"]<=15
                         and audit["tested"]<=audit["branches"]<=3*audit["tested"],
                         "loss recovery regression failed")
                print("RECOVERY "+token,flush=True)
                import coach_pairs
                coach_pairs.regression(n)
                import retention_rules
                retention_rules.regression(n)
                import history_rules
                history_rules.regression(n)
                import recovery_options
                recovery_options.regression(n)
                import second_rules
                second_rules.regression(n)
                import trajectory_preference
                trajectory_preference.regression(n)
                import group_preference
                group_preference.regression(n)
                import ci_pendulum
                # Placement and deck selection are distinct native messages.
                ci_pendulum.exercise(n,pilot.model,guard)
                if n == 0:
                    import unittest, test_deck_capacity, test_paired_timing
                    suite=unittest.defaultTestLoader.loadTestsFromModule(test_deck_capacity)
                    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test_paired_timing))
                    dm.check(unittest.TextTestRunner().run(suite).wasSuccessful(),"allocation regression")


if __name__=="__main__":
    run([int(sys.argv[1])],lambda:None,
        lambda r:print("VALIDATED "+json.dumps(r,separators=(",",":")),flush=True))
