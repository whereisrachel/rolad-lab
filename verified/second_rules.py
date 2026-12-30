"""Public rules for disjoint main-phase options and paired contextual learning."""
from collections import Counter
from itertools import combinations
import numpy as np

PLANS=("continue","switch","set","battle","pass")

def classify(token,family,current):
    _,verb,_,phase,_=token
    if verb==0:
        return {1:"battle",3:"pass"}.get(phase)
    if verb in (1,5):
        return "set"
    if family and verb in (3,4,8):
        return "continue" if current==family else "switch"

def ensure(ok,reason):
    if not ok:
        raise ValueError(reason)

def condense(groups):
    result=[]
    seen=set()
    for batch,deal,arms in groups:
        ensure(deal not in seen and len(arms)>=2,"reused or unpaired deal")
        seen.add(deal)
        first=arms[0]
        used=set()
        for row in arms:
            ensure(row["split"]=="training" and row["verified"] and row["seat"]==1 and
                row["deal"]==deal and row["root"]==first["root"] and row["x"]==first["x"]
                and row["plan"] in PLANS and row["plan"] not in used and row["win"] in (0,1)
                and 0<=row["reserve"]<=1,"invalid branch")
            used.add(row["plan"])
        for a,b in combinations(arms,2):
            sign=a["win"]-b["win"]
            result.append((batch,a["x"],a["plan"],b["plan"],sign or .05*(a["reserve"]-b["reserve"]),
                           (1. if sign else .22)/max(1,len(arms)-1)))
    return result

def feature(x,p):
    row=np.zeros((len(PLANS),len(x)+1))
    row[PLANS.index(p)]=[1.,*x]
    return row.ravel()

def fit(rows,folds):
    # One unit of evidence per deal, irrespective of how many alternatives were offered.
    a=[]; y=[]; weights=[]; groups=[]
    for batch,x,p,q,value,weight in rows:
        z=feature(x,p)
        if q:
            z-=feature(x,q)
        ensure(0<weight<=1 and abs(value)<=1 and np.isfinite(z).all(),"invalid evidence")
        a.append(z); y.append(value); weights.append(weight); groups.append(batch)
    a=np.asarray(a); y=np.asarray(y); weights=np.asarray(weights); groups=np.asarray(groups)
    out=[]
    for k in [-1,*range(folds)]:
        w=weights if k<0 else weights*(groups!=k)
        mat=a.T*w
        result=np.linalg.solve(mat@a+np.eye(a.shape[1])*5,mat@y)
        ensure(np.isfinite(result).all(),"nonfinite fit")
        out.append(result.tolist())
    return out

def select(model,x,opts,baseline):
    # Prefer staying with the full player's action when ranks are unstable.
    if baseline not in opts or len(opts)<2:
        return None,{}
    z=np.asarray(model["weights"])
    scores={p:z@feature(x,p) for p in opts}
    pick=max(opts,key=lambda k:scores[k][0])
    confidence=scores[pick]-scores[baseline]
    stable=all((scores[pick][1:]>=scores[k][1:]).mean()>=.75 for k in opts)
    allow=(pick!=baseline and model["support"].get(pick,0)>=6 and stable and
           confidence[0]>=.08 and np.quantile(confidence[1:],.2)>.015)
    return (pick if allow else None),{k:float(v[0]) for k,v in scores.items()}

def regression(i):
    ensure([classify((0,0,0,p,0),None,"x") for p in (0,1,2,3)]==[None,"battle",None,"pass"],"phase confusion")
    ensure(classify((1,1,0,0,0),None,"x")=="set","set confusion")
    goal=PLANS[i%5]
    def arms(d):
        return [dict(plan=p,deal=d,seat=1,root=d,x=[1.,0.],split="training",verified=True,
                     win=int(p==goal),reserve=.2) for p in PLANS]
    pairs=condense([(n%4,n,arms(n)) for n in range(12)])
    model=dict(weights=fit(pairs,4),support={p:12 for p in PLANS})
    baseline=PLANS[(i+1)%5]
    opts=dict(zip(PLANS,range(5)))
    ensure(select(model,[1.,0.],opts,baseline)[0]==goal,"bad preference")
    ensure(select(model,[1.,0.],opts,goal)[0] is None,"unnecessary change")
    model["support"]={}
    ensure(select(model,[1.,0.],opts,baseline)[0] is None,"unsupported plan")
    for patch in (dict(verified=False),dict(seat=0),dict(split="test"),dict(root=3),dict(plan="set")):
        rows=arms(1)
        rows[0].update(patch)
        try:
            condense([(0,1,rows)])
        except ValueError:
            continue
        raise ValueError("accepted invalid arm")
    print("SECOND OK",i,flush=True)
