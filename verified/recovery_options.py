"""Option-level learning with paired terminal feedback. No engine or private inputs."""
from collections import Counter
import numpy as np

PLANS=("continue","switch","abandon")

def allowed(actions,engine):
    # Each entry is (legal index, available family, defensive set, phase exit).
    opts={}
    for i,family,defense,exit_phase in actions:
        if family:
            opts.setdefault("continue" if family==engine else "switch",i)
        if defense or exit_phase:
            opts.setdefault("abandon",i)
    return opts

def ensure(flag,reason):
    if not flag:
        raise ValueError(reason)

def features(context,plan):
    ensure(plan in PLANS,"unknown plan")
    x=np.asarray(context,dtype=float)
    ensure(x.ndim==1 and np.isfinite(x).all() and np.abs(x).max()<=1,"invalid context")
    out=np.zeros((3,len(x)+1))
    out[PLANS.index(plan)]=np.r_[1.,x]
    return out.ravel()

def train(history,comparisons):
    # Weak observational backing. Matched comparisons get primary weight.
    rows=[]
    count=Counter()
    seen=set()
    for x,plan,win,weight in history:
        ensure(win in (0,1) and 0<weight<=1,"invalid history")
        rows.append((features(x,plan),float(win)-.5,weight))
        count["prior_"+plan]+=1
    ensure(len(rows)>0,"missing historical evidence")
    for deal,branches in comparisons:
        ensure(deal not in seen and branches,"duplicate or empty deal")
        seen.add(deal)
        base=branches[0]
        arms=set()
        for b in branches:
            ensure(b["deal"]==deal and b["split"]=="training" and b["verified"] and
                   b["root"]==base["root"] and b["context"]==base["context"] and
                   b["plan"] in PLANS and b["plan"] not in arms and b["win"] in (0,1)
                   and 0<=b["reserve"]<=1,"unmatched continuation")
            arms.add(b["plan"])
            count["paired_"+b["plan"]]+=1
        for j,b in enumerate(branches):
            for c in branches[:j]:
                v=features(b["context"],b["plan"])-features(c["context"],c["plan"])
                sign=b["win"]-c["win"]
                # A small secondary target only breaks outcome ties.
                target=sign or .06*(b["reserve"]-c["reserve"])
                rows.append((v,target,(1 if sign else .25)/max(1,len(branches)-1)))
                count["pairs"]+=1
                count["decisive"]+=int(bool(sign))
    ensure(count["pairs"]>0,"no matched options")
    x,y,w=map(np.asarray,zip(*rows))
    fit=np.linalg.solve((x.T*w)@x+4*np.eye(x.shape[1]),x.T@(w*y))
    ensure(np.isfinite(fit).all(),"nonfinite weights")
    return dict(weights=fit.tolist(),counts=dict(count))

def select(model,x,options,baseline,expert):
    ensure(len(options)>1 and set(options)<=set(PLANS),"no genuine choice")
    scores={p:float(features(x,p)@model["weights"])+(.035 if p==expert else 0.)
            for p in options}
    order=sorted(scores,key=scores.get,reverse=True)
    margin=scores[order[0]]-scores[order[1]]
    # Retain the parent in unsupported and close decisions.
    chosen=order[0] if margin>=(.045 if baseline in options else .09) and model["counts"].get("paired_"+order[0],0)>=3 else None
    return chosen,scores

def regression(shard):
    opts=allowed([(2,"a",False,False),(0,"b",False,False),(3,None,True,False)],"a")
    ensure(opts=={"continue":2,"switch":0,"abandon":3},"option routing")
    ensure("abandon" not in allowed([(1,None,False,False)],"a"),"false abandon")
    x=[1.,0.,shard/16]
    goal=PLANS[shard%3]
    def arms(n):
        return [dict(deal=n,plan=p,context=x,root=n,verified=True,split="training",
                     win=int(goal==p),reserve=.5) for p in PLANS]
    history=[(x,p,0,.1) for p in PLANS]
    model=train(history,[(i,arms(i)) for i in range(12)])
    ensure(select(model,x,opts,None,None)[0]==goal,"wrong matched winner")
    for patch in (dict(root=9),dict(verified=False),dict(split="evaluation"),
                  dict(context=[0,0,0]),dict(deal=12),dict(plan="switch")):
        b=arms(1)
        b[0].update(patch)
        try:
            train(history,[(1,b)])
        except ValueError:
            continue
        raise ValueError("accepted bad pair")
    print("OPTIONS OK",shard,flush=True)
