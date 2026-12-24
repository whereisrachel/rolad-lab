"""Paired early-access experiment and two legal sequencing policies. Public assets only."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json, os, random
from pathlib import Path
import arena as a

SPLIT="early-access-718010"
INTERRUPT={14558127,10045474}


def matched(m,i):
    # Condition on no Ash or Impermanence in the original five, keep draw six intact.
    rng=random.Random(a.canonical([SPLIT,m.foe,i]))
    for j in range(100):
        (opp,own),seed=a.deal(m,SPLIT+"-"+str(j),i)
        if not INTERRUPT.intersection(own[:5]) and INTERRUPT.issubset(own[6:]):
            break
    else:
        raise a.Invalid("no eligible deal")
    pos=rng.randrange(5)
    def swap(trap):
        order=list(own)
        k=rng.choice([k for k,c in enumerate(own) if k>=6 and (c in INTERRUPT)==trap])
        order[pos],order[k]=order[k],order[pos]
        return ((opp,tuple(order)),seed)
    return ((opp,own),seed),swap(False),swap(True)


def sequence(mode,used):
    def policy(tp,o,rank,scores):
        x=rank[0]
        menu=o["actions_"][0]
        if tp!=1 or used or o["global_"][0,4]!=2 or menu[x,3]!=1:
            return x
        used.append(False)
        # Protect Artmage / Power Patron effects with Nervedo or lead with a secondary engine.
        priority=[17473466] if mode==3 else [60764609,98567237,24461358,1122030]
        for c in priority:
            for y in rank:
                sp=int(menu[y,0])
                if menu[y,4]==8 and sp and o["cards_"][0,sp-1,2]==2 and a.card(o,y)==c:
                    used[0]=x!=y
                    return y
        return x
    return policy


def worker(path,f,start):
    a.init(os.environ["ROLAD_RUN"])
    p=a.Policy(path)
    m=a.Match(f,1)
    result=Counter()
    for i in range(start,start+50):
        worlds=matched(m,i)
        games=[]
        for j in range(5):
            used=[]
            w=worlds[j] if j<3 else worlds[0]
            r=a.play(m,w,[p,p],sequence(j,used) if j>=3 else None)
            if j>=3 and not any(used):
                a.require(r["replay"]==games[0]["replay"],"identical path mismatch")
            games.append(r)
            result[f"fired{j}"]+=int(any(used))
            result["moves"]+=r["moves"]
            result[f"wins{j}"]+=r["win"]
        for left,right in ((0,1),(0,2),(0,3),(0,4),(1,2)):
            z=games[right]["win"]-games[left]["win"]
            result[f"g{left}{right}"]+=int(z==1)
            result[f"l{left}{right}"]+=int(z==-1)
        result["n"]+=1
    return a.ASSETS,p.id,result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("model",type=Path)
    parser.add_argument("deck",type=int)
    parser.add_argument("shard",type=int)
    args=parser.parse_args()
    f=a.OPPS[args.deck]
    with ProcessPoolExecutor(max_workers=3) as pool:
        tasks=[pool.submit(worker,args.model.resolve(),f,args.shard*150+j*50) for j in range(3)]
        parts=[t.result() for t in tasks]
    a.require(len({p[:2] for p in parts})==1,"inconsistent assets")
    stats=Counter()
    for e,w,c in parts:
        stats.update(c)
    print("ACCESS_RESULT "+a.canonical(dict(deck=f,shard=args.shard,engine=e,weights=w,stats=stats)))
