"""Causal trajectory heads. Test with invented positions only."""
import torch
from torch import nn

def partition(deal):
    return "audit" if int(deal[-8:],16)%8==0 else "train"

def training_group(group):
    return int(group[:8],16)%5!=0

def check_split(train,audit):
    if not train or not audit or set(train).intersection(audit):
        raise ValueError("empty or overlapping partitions")

class Advisor(nn.Module):
    """Only public current observation, known cards and proposed action enter forward."""
    def __init__(self,table,classes):
        super().__init__()
        self.cards=nn.Embedding.from_pretrained(table.detach().clone(),freeze=True,padding_idx=0)
        self.project=nn.Sequential(nn.Linear(table.shape[1],24,bias=False),nn.LayerNorm(24),nn.Tanh())
        self.symbol=nn.Embedding(257,6,padding_idx=0)
        self.obs=nn.Sequential(nn.Linear(50+24+6,48),nn.LayerNorm(48),nn.SiLU())
        self.cell=nn.GRU(48+24+24,64,batch_first=True)
        self.forecast=nn.Linear(64,1+4*16)
        self.route=nn.Linear(48+64,classes)

    def forward(self,x,ids,symbols):
        table=self.project(self.cards.weight)
        embeddings=nn.functional.embedding(ids,table,padding_idx=0)
        present=ids[...,1:].ne(0).unsqueeze(-1)
        hand=(embeddings[...,1:,:]*present).sum(-2)/present.sum(-2).clamp_min(1).sqrt()
        s=self.symbol(symbols)
        now=self.obs(torch.cat([x,hand,s[...,0,:]],-1))
        z=torch.cat([now,embeddings[...,0,:],s[...,1:,:].flatten(-2)],-1)
        states,_=self.cell(z)
        # Predict the instructor's move from the pre-action prefix only.
        past=nn.functional.pad(states[:,:-1],(0,0,1,0))
        return self.forecast(states),self.route(torch.cat([now,past],-1))

def regression(shard):
    with torch.random.fork_rng(devices=[]),torch.inference_mode(False),torch.enable_grad():
        torch.manual_seed(177+shard)
        ids=torch.randint(0,12,(2,8,5))
        symbols=torch.randint(1,250,(2,8,5))
        x=torch.randn(2,8,50)
        table=torch.randn(12,15)
        m=Advisor(table,9)
        t=1+shard%6
        y,r=m(x,ids,symbols)
        ids[:,t:,0]=0
        symbols[:,t:,1:]=0
        x[:,t+1:]=0
        p,q=m(x,ids,symbols)
        torch.testing.assert_close(y[:,:t],p[:,:t])
        torch.testing.assert_close(r[:,:t+1],q[:,:t+1])
        assert not torch.allclose(y[:,t:],p[:,t:])
        opt=torch.optim.SGD(m.parameters(),lr=.01)
        (p.square().mean()+q.square().mean()).backward()
        assert m.cell.weight_hh_l0.grad.abs().sum()>0
        opt.step()
        assert torch.equal(table,m.cards.weight)
        train,audit=set(),set()
        for n in range(shard*128,(shard+1)*128):
            key=f"{n:064x}"
            (train if partition(key)=="train" else audit).add(key)
        check_split(train,audit)
        try:
            check_split(train,audit|train)
        except ValueError:
            pass
        else:
            raise AssertionError("overlap allowed")
    print("HISTORY OK",shard,flush=True)
