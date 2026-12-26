"""Train distinct second-seat and attacking pilots against committed greedy play."""
from pathlib import Path
import argparse
import copy
import time
import json

import numpy as np
import torch
from torch.nn import functional as F
from duel_gpu import a,write,tensor
import duel_gpu as d
from league_fast import ParallelGames,accelerate

TEMP=.72
HORIZON=96
UPDATES=150
LR=0.00018

class BoardGames(ParallelGames):
    def __init__(self,seed):
        first=[]
        self.envs=[]
        for f in a.OPPS:
            for _ in range(2):
                e=a.ygoenv.make(task_id="YGOPro-v1",env_type="gymnasium",num_envs=d.BATCH,
                    num_threads=1,seed=seed+101*len(self.envs),deck1=f,deck2=a.FOCUS,
                    max_options=128,n_history_actions=32,play_mode="self",async_reset=False,
                    greedy_reward=False,timeout=60,oppo_info=False,player=-1,max_steps=1000)
                self.envs.append(e)
                first.append(e.reset())
        size=10*d.BATCH
        self.seats=np.ones(size,int)
        self.length=np.zeros(size,int)
        self.reset=np.zeros(size,bool)
        self.count=np.zeros((10,2),int)
        self.observe(first)
        self.learner=(np.arange(size)%d.BATCH)<19
        self.frozen=(np.arange(size)%d.BATCH)%3==0


def own_returns(values,sides,rewards,end,reset,tail,lam=.975):
    # Discount in decisions made by this player, skipping intervening adversary choices.
    result=np.zeros_like(values)
    next_returns=np.stack([tail,-tail])
    for j in reversed(range(len(values))):
        signed=np.where(sides[j],rewards[j],-rewards[j])
        next_returns=np.where(end[j],np.stack([signed,-signed]),next_returns)
        target=np.where(sides[j],next_returns[0],next_returns[1])
        advantage=np.where(reset[j],0,target-values[j])
        result[j]=advantage
        update=values[j]+lam*advantage
        next_returns[0]=np.where(sides[j]&~reset[j],update,next_returns[0])
        next_returns[1]=np.where(~sides[j]&~reset[j],update,next_returns[1])
    return result


class Specialist(d.League):
    def __init__(self,model,games,ck):
        super().__init__(model,games)
        for actor,state in zip(self.actors,ck["actors"],strict=True):
            actor.load_state_dict(state)
        self.value.load_state_dict(ck["critic"])
        self.opt=torch.optim.Adam(self.params,lr=LR,eps=1e-5)
        self.fixed=copy.deepcopy(torch.nn.ModuleList(self.actors)).requires_grad_(False)
        self.learned=np.zeros(2,int)

    @torch.no_grad()
    def collect(self):
        g=self.g
        samples=[]
        timepoints=[]
        for _ in range(HORIZON):
            reset=g.reset
            side=g.focus
            restrict=d.forbidden(g.obs,side,reset)
            typ=g.obs["actions_"][:,0,3]
            live=(~reset)&(side==g.learner)&~np.isin(typ,[11,13])
            self.mem,h,fa,mask,ok=d.encode(self.net,g.obs,self.mem,g.tp,reset)
            legal=mask|tensor(restrict[:,:mask.size(1)])
            v=self.value(h).flatten()
            focus=tensor(side)[:,None]
            current=torch.where(focus,*(actor(h,fa,mask) for actor in self.actors))
            anchor=self.net.actor(h,fa,mask)
            rival=torch.where(tensor(g.frozen)[:,None],anchor,current)
            scores=torch.where(tensor(side==g.learner)[:,None],current,rival)
            scores=(scores/TEMP).masked_fill(legal,-1e9)
            noise=-torch.empty_like(scores).exponential_().log()
            acts=(scores+noise*tensor(live)[:,None]).argmax(1)
            lp=F.log_softmax(scores,1).gather(1,acts[:,None]).flatten()
            cpu=torch.stack([acts.float(),v,lp,ok.float()],1).cpu().numpy()
            a.require(np.isfinite(cpu).all() and np.array_equal(cpu[:,3]==0,reset),"bad inference")
            valid=live & ((g.obs["actions_"][:,:,3]!=0).sum(1)-restrict.sum(1)>1)
            self.learned += [int((valid&side).sum()),int((valid&~side).sum())]
            # Preserve all value targets but focus policy learning on actual tactical choices.
            r,done=g.step(cpu[:,0].astype(np.int32))
            timepoints.append((cpu[:,1],side,r,done,reset))
            samples.append((h,fa,mask,legal,focus.flatten(),acts,lp,v,tensor(valid)))
            self.steps+=int((~reset).sum())
        _,h,_,_,_=d.encode(self.net,g.obs,self.mem,g.tp,g.reset)
        tail=self.value(h).flatten().cpu().numpy()*np.where(g.focus,1.,-1.)
        adv=own_returns(*(np.stack(x) for x in zip(*timepoints)),tail)
        return samples,adv,np.stack([~x[-1] for x in timepoints])

    def update(self,data,adv,live):
        stats=[]
        for width in sorted({r[1].size(1) for r in data}):
            ids=[i for i,r in enumerate(data) if r[1].size(1)==width]
            h,fa,mask,banned,side,act,old,v,train=(torch.cat([data[i][j] for i in ids]) for j in range(9))
            ix=tensor(np.flatnonzero(live[ids].flatten()))
            A=tensor(adv[ids].flatten())
            for b in ix[torch.randperm(len(ix),device=d.DEVICE)].split(768):
                x,y,m=h[b],fa[b],mask[b]
                target=v[b]+A[b]
                vf=(self.value(x).flatten()-target).square().mean()
                def predict(actors):
                    sc=torch.where(side[b,None],*(actor(x,y,m) for actor in actors))
                    return F.log_softmax((sc/TEMP).masked_fill(banned[b],-1e9),1)
                logp=predict(self.actors)
                ref=predict(self.fixed)
                prior=(ref.exp()*(ref-logp)).sum(1)
                ratio=(logp.gather(1,act[b,None]).flatten()-old[b]).exp()
                gain=torch.minimum(A[b]*ratio,A[b]*ratio.clamp(.82,1.18))
                pg=((-gain+.012*prior)*train[b]).sum()/train[b].sum().clamp_min(1)
                loss=pg+.5*vf
                self.opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.params,.7,error_if_nonfinite=True)
                self.opt.step()
                stats.append(torch.stack([loss.detach(),prior.mean().detach(),vf.detach()]))
        return torch.stack(stats).mean(0).tolist()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("src",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--seed",type=int,default=937230)
    args=p.parse_args()
    src=args.src.resolve()
    out=args.out.resolve()
    out.mkdir(exist_ok=False)
    model,parent=d.setup(args.seed)
    path=src.parent/"round-0240.pt"
    check=json.loads((src/"checkpoint.json").read_text())
    a.require(a.hashfile(path)==check["sha256"] and (src/"verified.json").exists(),"unverified parent")
    ck=torch.load(path,map_location="cpu",weights_only=True)
    plan=dict(assets=a.ASSETS,parent=parent,source=a.hashfile(path),seed=args.seed,updates=UPDATES,
              code=a.hashfile(__file__),seat=1,order=list(a.OPPS),lr=LR,temp=TEMP,steps=HORIZON,
              lanes=320,role="19 learner ROLAD, 13 learner opponents in each 32")
    write(out/"plan.json",plan)
    accelerate(model)
    g=BoardGames(args.seed)
    league=Specialist(model,g,ck)
    t=time.monotonic()
    for n in range(1,UPDATES+1):
        batch,adv,live=league.collect()
        losses=league.update(batch,adv,live)
        del batch
        sec=time.monotonic()-t
        finish=n==UPDATES or (out/"STOP").exists() or sec>=3600
        save=league.checkpoint(out,n,plan) if n%50==0 or finish else None
        row=dict(n=n,steps=league.steps,games=int(g.count[:,1].sum()),sps=int(league.steps/sec),
                 decisions=league.learned.tolist(),elapsed=round(sec,2),statistics=losses,
                 saved=save,done=finish,errors=a.core.engine_errors())
        write(out/"progress.json",row)
        with (out/"history.jsonl").open("a") as log:
            print(a.canonical(row),file=log)
        if n%10==0 or n==1 or finish:print(row,flush=True)
        if finish:break

if __name__=="__main__":
    main()
