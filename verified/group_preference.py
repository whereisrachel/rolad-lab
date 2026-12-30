"""Whole-game preference training, balanced by deal, with a frozen-policy penalty."""
import math
import torch
from torch.nn import functional as F
import numpy as np

def contrasts(arms):
    # Share a single weight among all decisive alternatives from one world.
    if len(arms)!=3 or len({x["deal"] for x in arms})!=1:
        raise ValueError("unmatched world")
    if any(x["split"]!="practice" or not x["verified"] or x["win"] not in (0,1) for x in arms):
        raise ValueError("invalid source")
    unique={}
    for a in arms:
        if a["digest"] in unique and unique[a["digest"]]["win"]!=a["win"]:
            raise ValueError("contradictory replay")
        unique.setdefault(a["digest"],a)
    usable=[a for a in unique.values() if a["path"]]
    return [(w["path"],l["path"]) for w in usable if w["win"] for l in usable if not l["win"]]

def path_stats(net,path):
    # The probability ratio uses the same menu and frozen logits at every choice.
    feats=torch.from_numpy(np.concatenate([v[0] for v in path]))
    _,shifts=net(feats)
    terms=[]; costs=[]
    for d,(_,scores,index) in zip(shifts.split([len(x[0]) for x in path]),path,strict=True):
        z=torch.as_tensor(scores,dtype=d.dtype)
        logp=(z+d).log_softmax(0)
        diff=logp-z.log_softmax(0)
        terms.append(diff[index])
        costs.append((logp.exp()*diff).sum())
    return torch.stack(terms).sum(),torch.stack(costs).mean()

def objective(net,groups):
    if not groups or not all(groups):
        raise ValueError("missing preference")
    losses=[]
    for pairs in groups:
        examples=[]
        cache={}
        for win,lose in pairs:
            for path in (win,lose):
                if id(path) not in cache:
                    cache[id(path)]=path_stats(net,path)
            wp,wkl=cache[id(win)]
            lp,lkl=cache[id(lose)]
            scale=math.sqrt((len(win)+len(lose))/2)
            examples.append(F.softplus((lp-wp)/scale)+.2*(wkl+lkl))
        losses.append(torch.stack(examples).mean())
    return torch.stack(losses).mean()

def regression(i):
    class Model(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.w=torch.nn.Parameter(torch.tensor(0.))
        def forward(self,x):
            return None,x[:,0]*self.w
    net=Model()
    def arm(key,value):
        m=(np.array([[1.],[-1.]],np.float32),[.2,.1],1-value)
        return dict(deal=i,digest=key,win=value,path=[m]*(1+i%6),verified=True,split="practice")
    a,b,c=arm("a",1),arm("b",0),arm("c",0)
    one=contrasts([a,b,b])
    two=contrasts([a,b,c])
    assert len(one)==1 and len(two)==2 and not contrasts([b,b,c])
    loss=objective(net,[one,two])
    assert torch.allclose(loss,objective(net,[one]))
    loss.backward()
    assert net.w.grad<0
    with torch.no_grad():
        net.w.add_(.1)
        assert objective(net,[two])<loss
    for kw in (dict(deal=i+1),dict(split="transfer"),dict(verified=False),dict(digest="a")):
        try:
            contrasts([a,b,dict(c,**kw)])
        except ValueError:
            continue
        raise ValueError("invalid comparison accepted")
    print("GROUP OK",i,flush=True)
