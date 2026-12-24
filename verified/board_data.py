"""Public training data for learning future boards after candidate actions."""
import base64
import zlib
import argparse
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import os
from pathlib import Path
import random

import numpy as np
import torch
import arena as a

SPLIT="board-roll-847315"
N=104
PROCESSES=4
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


DEPTH=4


def board(o):
    """A ROLAD observation only. No opposing hand, deck order or hidden identity."""
    g=o["global_"][0]
    values=[int(g[0])*256+int(g[1]),int(g[2])*256+int(g[3]),
            int(g[4]),int(g[5]),*map(int,g[8:22])]
    cards=[]
    for c in o["cards_"][0]:
        loc=int(c[2])
        side=int(c[4])
        if loc<2 or (side and loc in (2,7)):
            continue
        idx=int(c[0])*256+int(c[1])
        if side and int(c[5]) not in (1,4,5):
            idx=0
        if loc in (3,4):
            cards.append([loc+8*side,idx,int(c[3]),int(c[5]),int(c[6]),int(c[11]),
                          int(c[12])*256+int(c[13]),int(c[14])*256+int(c[15])])
        else:
            cards.append([loc+8*side,idx])
    return [values,sorted(cards)]


def active(o,opts):
    return len(opts)>1 and int(o["actions_"][0,0,3]) in (1,2,3,6,7,8,10)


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
            self.future=[]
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
        self.frames=[]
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
            pos,features,gap=features
            own=self.frames[pos+1:pos+1+DEPTH]
            self.counts.append([self.frames[pos][0],features,gap,own,self.future,self.original,winner])
            self.stats["branches"]+=1
        self.restart()

    def move(self,scores):
        opts=a.legal(self.o,self.tp==1)
        act=max(opts,key=lambda i:float(scores[i]))
        if self.tp==1 and active(self.o,opts):
            if self.target is None:
                self.frames.append([board(self.o),tokens(self.o,act)])
            elif len(self.future)<DEPTH:
                self.future.append([board(self.o),tokens(self.o,act)])
        if self.target is None:
            info=pair(self.o,opts,scores) if self.tp==1 and int(self.o["global_"][0,4])==2 else None
            if info:
                x,y,features,gap=info
                turn,msg=features[:2]
                # Sample one decision for each stage, weighted toward close calls.
                stage="main" if msg==1 else "select" if msg in (3,10) else "react"
                priority=self.rng.expovariate(1/(1+gap))
                if stage not in self.reservoir or priority<self.reservoir[stage][0]:
                    mem=[tuple(x.clone() for x in state) for state in self.mem]
                    self.reservoir[stage]=(priority,self.n,mem,self.tp,a.view(self.o),y,(len(self.frames)-1,features,round(gap,3)))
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
    counts,stats=[],Counter()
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
    a.require(stats["deals"]==N and len(counts)==stats["branches"],"bad totals")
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
    c=[]
    s=Counter()
    for e,w,counts,stats in parts:
        c.extend(counts)
        s.update(stats)
    payload=base64.b64encode(zlib.compress(a.canonical(c).encode(),6)).decode()
    for i in range(0,len(payload),6000):
        print("BOARD_CHUNK "+payload[i:i+6000])
    print("BOARD_RESULT "+a.canonical(dict(deck=f,shard=args.shard,engine=e,weights=w,stats=s,
          records=len(c),digest=a.fingerprint(c),size=len(payload),depth=DEPTH)))
