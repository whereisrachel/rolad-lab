"""Fresh, paired CPU pressure benchmark using only published weights and deck lists."""
import argparse
from collections import Counter
import json,os
from pathlib import Path
import numpy as np
import torch
import arena as a

SPLIT="public-pressure-800724"
ARMS=("normal","delay","pivot","pressure")
MOVES=(3,4,8)


def choose(mode,o,rank,tp,used):
    act=rank[0]
    if used or not mode or len(rank)<2:
        return act
    turn=int(o["global_"][0,4])
    menu=o["actions_"][0]
    msg=int(menu[act,3])
    # Compare interrupting immediately vs saving it, once per duel.
    if mode==1 and tp==1 and turn==1 and msg==2:
        picks=[i for i in rank if menu[i,4]==8 and a.card(o,i) in a.TRAPS]
        cancels=[i for i in rank if menu[i,4]==9]
        if picks and cancels and act in [picks[0],cancels[0]]:
            return cancels[0] if act in picks else picks[0]
    # Different starter, including escaping an early phase change.
    if mode==2 and tp==1 and turn==2 and msg==1:
        for i in rank[1:]:
            if menu[i,4] in MOVES and a.card(o,i)!=a.card(o,act):
                return i
    # Opponent challenges the first missed response on the board-breaking turn.
    if mode==3 and tp==0 and turn==2 and msg==2 and menu[act,4]==9:
        for i in rank[1:]:
            if menu[i,4]==8:
                return i
    return act


def tally(rows,mode):
    c=Counter()
    effects=Counter()
    for games in rows.values():
        left,right=games[0],games[mode]
        a.require(left["deal"]==right["deal"],"changed deal")
        k=right["change"]
        delta=right["win"]-left["win"]
        if k:
            c["fired"]+=1
            effects[(k,delta)]+=1
        else:
            a.require(left["trace"]==right["trace"] and delta==0,"unmodified path changed")
        c["wins"]+=right["win"]
        c["base"]+=left["win"]
        c["gain"]+=int(delta>0)
        c["loss"]+=int(delta<0)
    return dict(n=len(rows),**c,groups=[[k,z,v] for (k,z),v in sorted(effects.items())])


def play(pilot,m,w,mode):
    changed=[]
    def policy(tp,o,rank,scores):
        before=rank[0]
        after=choose(mode,o,rank,tp,changed)
        if after!=before:
            changed.append("%s/%s"%(a.card(o,before),a.card(o,after)))
        return after
    result=a.play(m,w,[pilot,pilot],policy)
    return dict(win=result["win"],change=changed[0] if changed else "",
                deal=result["deal"],trace=result["replay"],moves=result["moves"])


def main():
    p=argparse.ArgumentParser()
    p.add_argument("weights",type=Path)
    p.add_argument("deck",type=int)
    p.add_argument("shard",type=int)
    args=p.parse_args()
    path=args.weights.resolve()
    a.init(os.environ["ROLAD_RUN"])
    pilot=a.Policy(path)
    m=a.Match(a.OPPS[args.deck],1)
    rows={}
    for i in range(100*args.shard,100*(args.shard+1)):
        w=a.deal(m,SPLIT,i)
        rows[i]=[play(pilot,m,w,j) for j in range(len(ARMS))]
        if len(rows)%25==0:
            print("completed deals",len(rows),flush=True)
    result=dict(deck=m.foe,shard=args.shard,engine=a.ASSETS,weights=pilot.id,
        decisions=sum(x["moves"] for g in rows.values() for x in g),
        results={ARMS[j]:tally(rows,j) for j in range(1,4)})
    print("PRESSURE_RESULT "+a.canonical(result),flush=True)


if __name__=="__main__":
    main()
