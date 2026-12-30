"""Decision-pair checks used by the native trainer and synthetic CI fixtures."""
import torch

def cells(opponents):
    if len(opponents)!=5 or len(set(opponents))!=5:
        raise ValueError("expected five distinct opponents")
    return [(foe,seat) for foe in opponents for seat in (0,1)]

def preference(x,y,point):
    j=point["step"]
    p,q=(bytes.fromhex(r["actions"]) for r in (x,y))
    if (any(x[k]!=y[k] for k in ("deal","foe","seat","i")) or
        not 0<=j<min(len(p),len(q)) or p[:j]!=q[:j] or
        not p[j]==point["old"]!=point["new"]==q[j] or
        any(r["win"] not in (0,1) for r in (x,y))):
        raise ValueError("unmatched decision pair")
    if x["win"]==y["win"]:
        return None
    return (p[j],q[j]) if x["win"] else (q[j],p[j])

def objective(scores,positive,negative):
    # Include every legal action in the normalization, even for a two-way fork.
    if positive==negative or not 0<=min(positive,negative)<=max(positive,negative)<scores.numel():
        raise ValueError("bad preference")
    return (torch.nn.functional.softplus(scores[negative]-scores[positive])
            -.25*scores.log_softmax(0)[positive])

def regression(shard):
    schedule=cells(range(5))
    assert len(set(schedule))==10 and sum(s for _,s in schedule)==5
    x=dict(deal="a",foe="a",seat=shard%2,i=shard,actions="010203",win=0)
    y=dict(x,actions="010003",win=1)
    t=dict(step=1,old=2,new=0)
    assert preference(x,y,t)==(0,2)
    assert preference(dict(x,win=1),y,t) is None
    assert preference(dict(x,win=1),dict(y,win=0),t)==(2,0)
    for bad in (dict(y,deal="b"),dict(y,actions="030003"),dict(y,seat=1-x["seat"]),
                dict(y,win=-1),dict(y,actions="01")):
        try:
            preference(x,bad,t)
        except ValueError:
            continue
        raise AssertionError("accepted a mismatched pair")
    z=torch.tensor([-.2,0.,.2],requires_grad=True)
    for _ in range(5):
        grad,=torch.autograd.grad(objective(z,*preference(x,y,t)),z)
        z=(z-.15*grad).detach().requires_grad_()
    assert z.argmax().item()==0
    print("COACH PAIR OK",shard,flush=True)
