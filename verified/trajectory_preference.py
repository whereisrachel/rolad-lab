"""Learn from complete trajectories using invented menus for regression checks."""
import math
import numpy as np
import torch
from torch.nn import functional as F

def log_ratios(model,trajectory):
    # Identical legal menus and parent logits on both sides of each log ratio.
    features=torch.from_numpy(np.concatenate([r[0] for r in trajectory]))
    _,delta=model(features)
    pieces=delta.split([len(r[0]) for r in trajectory])
    terms=[]
    for d,(_,scores,index) in zip(pieces,trajectory):
        z=torch.as_tensor(scores,dtype=d.dtype)
        terms.append((z+d).log_softmax(0)[index]-z.log_softmax(0)[index])
    return torch.stack(terms).sum()

def preference(model,win,lose):
    scale=math.sqrt(max(1,(len(win)+len(lose))/2))
    return F.softplus(-(log_ratios(model,win)-log_ratios(model,lose))/scale)

def regression(i):
    # Test cancellation, shift invariance and direction of a whole-path update.
    class Demo(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.a=torch.nn.Parameter(torch.tensor(0.))
        def forward(self,x):
            return None,x[:,0]*self.a
    model=Demo()
    x=np.array([[1.],[-1.]],np.float32)
    def make(j,s=0.):
        return x,[.3+s,.1+s],j
    common=[make(i%2)]*(1+i%5)
    good=common+[make(0)]*(1+i%3)
    bad=common+[make(1)]
    before=preference(model,good,bad)
    assert abs(float(before.detach())-math.log(2))<1e-5
    before.backward()
    assert model.a.grad<0 and torch.isfinite(model.a.grad)
    with torch.no_grad():
        model.a.add_(.1)
        assert preference(model,good,bad)<before<preference(model,bad,good)
        assert abs(float(log_ratios(model,[make(1,3.)])-log_ratios(model,[make(1)])))<1e-6
        assert abs(float(log_ratios(model,common+good)-log_ratios(model,good)-log_ratios(model,common)))<1e-5
    print("TRAJECTORY OK",i,flush=True)
