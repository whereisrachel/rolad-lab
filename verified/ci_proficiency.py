"""Exercise public-fixture gradients and matched replay. No comparative scores or weight exports."""
import proficiency_rules as rules
import copy
import time
import os
from pathlib import Path
import sys
import tempfile
import torch
import arena as a
import deck_matrix as matrix
import deck_games as games


def main(arm):
    matrix.check(arm in matrix.ARMS,"unknown test arm")
    path=Path(os.environ["RESEARCH_FIXTURE"])
    matrix.check(a.hashfile(path)=="fae03ce16f1d9951d5f44108be286a8c7a0400547fbc6eb56d03911c2b09c756",
                 "wrong test model")
    with tempfile.TemporaryDirectory() as td:
        matrix.register(a,os.environ["ROLAD_RUN"],td)
        fixed=a.Policy(path).model.requires_grad_(False)
        shared=copy.deepcopy(fixed).requires_grad_(True)
        shared_opt=torch.optim.Adam(shared.parameters(),lr=1e-5,eps=1e-5)
        jobs=[]
        for i,k in enumerate(rules.shared_slots(0)):
            m=a.Match(a.OPPS[0],1,"trial-"+k)
            w=matrix.order("balanced",m.foe,1,i,a.DECK[m.foe],a.DECK[m.focus])
            jobs.append((m,w,i))
        mixed=games.play(jobs,shared,[fixed],True,90,lambda:None)
        games.update(shared,shared_opt,mixed,90,lambda:None)
        learner=copy.deepcopy(shared).requires_grad_(True)
        opt=torch.optim.Adam(learner.parameters(),lr=1e-5,eps=1e-5)
        def panel(stage,salt="main"):
            jobs=[]
            for i,seat in enumerate([1,1,0,1]):
                m=a.Match(a.OPPS[0],seat,"trial-"+arm)
                w=matrix.order(stage,m.foe,seat,i,a.DECK[m.foe],a.DECK[m.focus],salt)
                jobs.append((m,w,i))
            return jobs
        def play(stage,salt="main"):
            return games.play(panel(stage,salt),learner,[fixed],stage=="train",90123,lambda:None)
        started=time.monotonic()
        batch=play("train")
        stats=games.update(learner,opt,batch,90123,lambda:None)
        elapsed=time.monotonic()-started
        print(arm,"verified simulation and update seconds",round(elapsed,3),
              "moves per second",round(sum(len(x.acts) for x in batch)/elapsed,1))
        # Rebuild an independent optimizer and reproduce both the sampled
        # trajectories and the entire subsequent update from the shared parent.
        clone=copy.deepcopy(shared).requires_grad_(True)
        clone_opt=torch.optim.Adam(clone.parameters(),lr=1e-5,eps=1e-5)
        repeat=games.play(panel("train"),clone,[fixed],True,90123,lambda:None)
        clone_stats=games.update(clone,clone_opt,repeat,90123,lambda:None)
        matrix.check(stats==clone_stats and [g.record for g in repeat]==[g.record for g in batch]
                     and all(torch.equal(v,clone.state_dict()[k]) for k,v in learner.state_dict().items()),
                     "training drift")
        changed={k.split(".")[0] for k,t in learner.state_dict().items()
                 if not torch.equal(t,shared.state_dict()[k])}
        matrix.check(changed=={"encoder","lstm","actor","critic"} and stats["steps"]==8,"update drift")
        left=play("control")
        right=play("control","replica")
        matrix.check([g.record for g in left]==[g.record for g in right],"replica mismatch")
        weak=[rules.Probe(weak_seed=999+i) for i in range(len(left))]
        degraded=games.play(panel("control"),learner,[fixed],False,90123,lambda:None,weak)
        matrix.check(all(x.record["deal"]==y.record["deal"] for x,y in zip(left,degraded,strict=True))
                     and any(x.acts!=y.acts for x,y in zip(left,degraded,strict=True)),
                     "weak-control intervention missing")
        code=rules.CARDS[arm][-1]
        probes=[]
        for i in range(12):
            m=a.Match(a.OPPS[0],1,"trial-"+arm)
            w=matrix.order("probe",m.foe,1,i,a.DECK[m.foe],a.DECK[m.focus])
            probes.append((m,rules.opening(w,1,code,i),i))
        for kind in ("timing","follow") if code in (matrix.GOLEM,matrix.DROPLET) else ("timing",):
            base=[rules.Probe(code,kind) for _ in probes]
            alt=[rules.Probe(code,kind,True) for _ in probes]
            runs=[games.play(probes,learner,[fixed],False,91,lambda:None,x) for x in (base,alt)]
            count=sum(rules.check_probe(b,c,x.acts,y.acts)
                      for b,c,x,y in zip(base,alt,*runs,strict=True))
            print(arm,code,kind,"observed pivots",count)
            if kind=="timing":
                matrix.check(count>0,"missing legal card effects")
        print(arm,"all groups updated, four deterministic repeats matched")


if __name__=="__main__":
    main(sys.argv[1])
