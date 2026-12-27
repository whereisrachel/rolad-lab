"""Exercise public-fixture gradients and matched replay. No comparative scores or weight exports."""
import copy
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
        learner=copy.deepcopy(fixed).requires_grad_(True)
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
        batch=play("train")
        stats=games.update(learner,opt,batch,90123,lambda:None)
        changed={k.split(".")[0] for k,t in learner.state_dict().items()
                 if not torch.equal(t,fixed.state_dict()[k])}
        matrix.check(changed=={"encoder","lstm","actor","critic"} and stats["steps"]==8,"update drift")
        left=play("control")
        right=play("control","replica")
        matrix.check([g.record for g in left]==[g.record for g in right],"replica mismatch")
        print(arm,"all groups updated, four deterministic repeats matched")


if __name__=="__main__":
    main(sys.argv[1])
