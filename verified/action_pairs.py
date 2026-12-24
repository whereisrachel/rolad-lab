"""Batched action comparisons on fresh public deals, for training only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import os
from pathlib import Path
import random

import numpy as np
import torch
import arena as a

SPLIT="pivot-train-372981"
N=120
PROCESSES=3
BATCH=24


def tokens(o,i):
    row=o["actions_"][0,i]
    return (a.card(o,i),int(row[4]),int(row[6]),int(row[7]),int(row[5]))


def pair(o,opts,scores):
    msg=int(o["actions_"][0,0,3])
    if len(opts)<2 or msg not in (1,2,3,6,7,8,10):
        return
    choices=sorted(opts,key=lambda i:-float(scores[i]))
    x=choices[0]
    left=tokens(o,x)
    for y in choices[1:]:
        gap=float(scores[x]-scores[y])
        if gap>4:
            return
        right=tokens(o,y)
        if left==right:
            continue
        turn=int(o["global_"][0,4])
        if turn>3:
            return
        return x,y,(turn,msg,*left,*right),gap


class Lane:
    def __init__(self,m,slot,model,todo,counts,stats):
        self.m=m
        self.slot=slot
        self.model=model
        self.todo=todo
        self.counts=counts
        self.stats=stats
        self.reservoir={}
        self.restart()

    def restart(self):
        self.done=False
        if self.reservoir:
            _,(_,steps,mem,side,view,act,features)=self.reservoir.popitem()
            self.e,self.o,self.tp=a.fresh(self.m,self.world,self.slot)
            for idx,old in enumerate(self.trace[:steps]):
                self.o,self.tp,end=a.step(self.e,old,self.tp,idx+1)
                a.require(end is None,"prefix ended")
            a.require(self.tp==side and a.view(self.o)==view and act in a.legal(self.o,side==1),
                      "pivot state changed")
            self.target=(side,features)
            self.n=steps+1
            self.mem=mem
            self.o,self.tp,end=a.step(self.e,act,self.tp,self.n)
            self.stats["forced"]+=self.n
            if end:
                self.finish(end[0])
            return
        if not self.todo:
            self.done=True
            return
        i=self.todo.pop()
        self.world=a.deal(self.m,SPLIT,i)
        self.rng=random.Random(a.canonical([SPLIT,self.m.foe,i,"choices"]))
        self.e,self.o,self.tp=a.fresh(self.m,self.world,self.slot)
        self.trace=[]
        self.mem=[self.model.init_rnn_state(1) for _ in range(2)]
        self.n=0
        self.target=None

    def finish(self,winner):
        if self.target is None:
            self.original=winner
            self.stats["deals"]+=1
            self.stats["wins"]+=int(winner==1)
        else:
            side,features=self.target
            delta=int(side==winner)-int(side==self.original)
            self.counts[(side,*features,delta)]+=1
            self.stats["branches"]+=1
        self.restart()

    def move(self,scores):
        opts=a.legal(self.o,self.tp==1)
        act=max(opts,key=lambda i:float(scores[i]))
        if self.target is None:
            info=pair(self.o,opts,scores)
            if info:
                x,y,features,gap=info
                turn,msg=features[:2]
                # Sample one decision for each stage, weighted toward close calls.
                if self.tp==1:
                    stage=(1,"reply" if turn==1 else "main" if msg==1 else
                           "follow" if msg in (3,10) else "reaction")
                else:
                    stage=(0,"build" if turn==1 else "disrupt")
                priority=self.rng.expovariate(1/(1+gap))
                if stage not in self.reservoir or priority<self.reservoir[stage][0]:
                    mem=[tuple(x.clone() for x in state) for state in self.mem]
                    self.reservoir[stage]=(priority,self.n,mem,self.tp,a.view(self.o),y,features)
            self.trace.append(act)
        self.n+=1
        a.require(self.n<1000,"timeout")
        self.e.send(np.array([act],np.int32))

    def receive(self):
        o,r,end,tr,info=self.e.recv()
        a.require(not tr[0] and abs(float(r[0]))==int(end[0]),"invalid result")
        if end[0]:
            return self.tp if r[0]>0 else 1-self.tp
        self.o,self.tp=o,int(info["to_play"][0])


@torch.inference_mode()
def run(path,deck,start):
    a.init(os.environ["ROLAD_RUN"])
    pilot=a.Policy(path)
    model=pilot.model
    m=a.Match(deck,1)
    todo=list(reversed(range(start,start+N)))
    counts,stats=Counter(),Counter()
    lanes=[Lane(m,i,model,todo,counts,stats) for i in range(BATCH)]
    while lanes:
        inp={k:torch.from_numpy(np.concatenate([t.o[k] for t in lanes])) for k in a.K}
        fa,fs,mask,valid=model.encoder(inp)
        prev=tuple(torch.cat([t.mem[t.tp][j] for t in lanes]) for j in range(2))
        nxt,h=model.lstm(prev,fs)
        scores=model.actor(h,fa,mask).numpy()
        a.require(bool(valid.all()) and np.isfinite(scores).all(),"bad inference")
        for i,t in enumerate(lanes):
            t.mem[t.tp]=tuple(x[i:i+1] for x in nxt)
            t.move(scores[i])
        ends=[t.receive() for t in lanes]
        stats["decisions"]+=len(lanes)
        for t,winner in zip(lanes,ends):
            if winner is not None:
                t.finish(winner)
        lanes=[t for t in lanes if not t.done]
        a.require(a.core.engine_errors()==0,"engine error")
    a.require(stats["deals"]==N and sum(counts.values())==stats["branches"],"bad totals")
    print("Completed",deck,start,dict(stats),flush=True)
    return a.ASSETS,pilot.id,counts,stats


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("path",type=Path)
    p.add_argument("deck",type=int)
    p.add_argument("shard",type=int)
    args=p.parse_args()
    f=a.OPPS[args.deck]
    with ProcessPoolExecutor(max_workers=PROCESSES) as pool:
        tasks=[pool.submit(run,args.path.resolve(),f,(args.shard*PROCESSES+j)*N) for j in range(PROCESSES)]
        parts=[t.result() for t in tasks]
    a.require(len({p[:2] for p in parts})==1,"asset drift")
    c=Counter()
    s=Counter()
    for e,w,counts,stats in parts:
        c.update(counts)
        s.update(stats)
    rows=[[*k,v] for k,v in sorted(c.items())]
    # Aggregate only action comparisons. No hands, trajectories or model parameters.
    for j in range(0,len(rows),150):
        print("ACTION_ROWS "+a.canonical(rows[j:j+150]))
    print("ACTION_RESULT "+a.canonical(dict(deck=f,shard=args.shard,engine=e,weights=w,stats=s,
                                          groups=len(rows),digest=a.fingerprint(rows))))
