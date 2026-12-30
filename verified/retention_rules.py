"""Matched generalization checks. A development pass never grants promotion."""
import math

def check(ok,why):
    if not ok:
        raise ValueError(why)

def drift_ok(kl,flips,total,forgot,delta):
    return (total>=10 and 0<=flips<=total*.02 and math.isfinite(kl) and
            -.00001<=kl<=.002 and forgot==0 and 0<delta<=.035001)

def summarize(panels,cells):
    check(len(cells)==len(set(cells))==10 and all((f,1-s) in cells and s in (0,1)
          for f,s in cells),"unbalanced panel")
    seen=set()
    wins=[0]*10
    parent=[0]*10
    gained=lost=changed=0
    for p in panels:
        check(p["split"]=="development" and p["actor"]==panels[0]["actor"] and
              p["parent"]==panels[0]["parent"],"model changed during evaluation")
        for i,((foe,seat),x,y) in enumerate(zip(cells,p["reference"],p["candidate"],strict=True)):
            check((foe,seat)==(x["foe"],x["seat"])==(y["foe"],y["seat"])
                  and x["i"]==y["i"] and x["deal"]==y["deal"] and x["deal"] not in seen
                  and x["win"] in (0,1) and y["win"] in (0,1),"invalid development pair")
            seen.add(x["deal"])
            wins[i]+=y["win"]
            parent[i]+=x["win"]
            gained+=y["win"]>x["win"]
            lost+=y["win"]<x["win"]
            changed+=x["actions"]!=y["actions"]
    by_seat=[sum(wins[s::2])-sum(parent[s::2]) for s in (0,1)]
    by_foe=[sum(wins[i:i+2])-sum(parent[i:i+2]) for i in range(0,10,2)]
    return dict(pairs=len(seen),gained=gained,lost=lost,changed=changed,wins=wins,parent=parent,
                by_seat=by_seat,by_foe=by_foe)

def verdict(stats):
    # Stop a deteriorating trial early. A tie or a small panel cannot qualify.
    n=stats["pairs"]
    if n>=20 and (min(stats["by_seat"])<0 or min(stats["by_foe"])<=-2):
        return "revert"
    if n>=40 and stats["gained"]<=stats["lost"]:
        return "inconclusive"
    if n<100:
        return "continue"
    if min(stats["by_foe"])<0 or min(stats["by_seat"])<=0:
        return "inconclusive"
    return "confirm"

def regression(shard):
    cells=[(i,s) for i in range(5) for s in range(2)]
    def panel(n):
        x=[dict(foe=f,seat=s,i=n*10+i,deal=(n,i),win=1-s,actions="a")
           for i,(f,s) in enumerate(cells)]
        return dict(split="development",actor="x",parent="p",reference=x,
                    candidate=[dict(y,win=1-y["win"],actions="b") for y in x])
    a,b=panel(shard*2),panel(shard*2+1)
    assert verdict(summarize([a,b],cells))=="revert"
    assert drift_ok(.001,1,50,0,.03) and not drift_ok(.001,1,50,1,.03)
    assert not drift_ok(.001,2,50,0,.03) and not drift_ok(float("nan"),0,50,0,.01)
    for bad in (a,dict(b,actor="other"),dict(b,split="training"),dict(b,candidate=b["candidate"][:-1])):
        try:
            summarize([a,bad],cells)
        except ValueError:
            continue
        raise AssertionError("bad matched evaluation accepted")
    print("RETENTION OK",shard,flush=True)
