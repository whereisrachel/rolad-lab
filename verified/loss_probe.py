"""One legal deviation on a matched deal. Only observable menus choose the pivots."""
from collections import Counter
import json
import os
from pathlib import Path
import sys
import tempfile
import arena as a
import deck_games as games
import deck_matrix as dm
import handtrap_matrix as ht

check=dm.check


def label(obs,i):
    v=int(obs["actions_"][0,i,4])
    return a.label(obs,i) if 0<=v<=9 else f"option {i}"


class Probe:
    def __init__(self,target=None):
        self.target=target
        self.switched=False
        self.choices={}

    def __call__(self,obs,rank,j):
        pick=rank[0]
        if self.target:
            if j==self.target["step"]:
                t=self.target
                check(not self.switched and a.view(obs)==t["view"] and pick==t["old"]
                      and t["new"] in rank and t["new"]!=pick,"different decision")
                self.switched=True
                return t["new"]
            return pick
        menu=obs["actions_"][0]
        turn=int(obs["global_"][0,4])
        if len(rank)<2 or turn not in (1,2) or int(menu[pick,3]) in (11,13):
            return pick
        verb=lambda i:int(menu[i,4])
        def add(kind,other):
            if kind not in self.choices and other!=pick:
                self.choices[kind]=dict(step=j,view=a.view(obs),old=pick,new=other,
                    chosen=label(obs,pick),alternative=label(obs,other),kind=kind,turn=turn)
        if turn==1:
            effects=[i for i in rank if verb(i) in (3,8) and a.card(obs,i) in ht.TRAPS]
            waits=[i for i in rank if verb(i)==9]
            if waits and effects and pick in waits+effects:
                other=waits[0] if pick in effects else effects[0]
                add("timing" if "timing" not in self.choices else "later response",other)
        else:
            engine=[i for i in rank if verb(i) in (3,4,8) and i!=pick]
            if int(menu[pick,3])==1 and engine:
                add("starter" if "starter" not in self.choices else "continuation",engine[0])
            elif verb(pick)==0:
                add("selection",rank[1])
        return pick


def same(row,record):
    return all(row[k]==record[k] for k in ("deal","actions","digest","win","reason"))


def verify(base,alt,point,switched):
    j=point["step"]
    x,y=(bytes.fromhex(r["actions"]) for r in (base,alt))
    check(switched and base["deal"]==alt["deal"] and base["win"]==0 and
          0<=j<min(len(x),len(y)) and x[:j]==y[:j] and x[j]==point["old"]
          and y[j]==point["new"] and x[j]!=y[j],"prefix mismatch")


def assess(jobs,player,rivals,guard,expected=None,limit=5):
    check(1<=limit<=5 and jobs and all(m.foe==dm.FOES[0] and m.seat==1 for m,_,_ in jobs),
          "expected Elfnote going second")
    probes=[Probe() for _ in jobs]
    def play(batch,observers):
        rows=[g.record for g in games.play(batch,player,rivals,False,317,guard,observers)]
        a.POOL.clear()
        return rows
    bases=play(jobs,probes)
    if expected is not None:
        check(len(expected)==len(bases),"unmatched replay set")
    results=[]
    work=[]
    for i,(base,probe) in enumerate(zip(bases,probes,strict=True)):
        match=expected is None or same(base,expected[i])
        results.append(dict(base=base,matched=match,trials=[]))
        if not match or base["win"]:
            continue
        for point in list(probe.choices.values())[:limit]:
            work.append((i,point))
    for offset in range(0,len(work),20):
        group=work[offset:offset+20]
        switches=[Probe(t) for _,t in group]
        rows=play([jobs[i] for i,_ in group],switches)
        for (i,t),row,sw in zip(group,rows,switches,strict=True):
            verify(bases[i],row,t,sw.switched)
            results[i]["trials"].append(dict(point=t,alt=row))
    check(a.core.engine_errors()==0,"engine fault")
    return results


def summarize(rows):
    matched=[r for r in rows if r["matched"]]
    lost=[r for r in matched if not r["base"]["win"]]
    tested=[r for r in lost if r["trials"]]
    hits=[{t["point"]["kind"] for t in r["trials"] if t["alt"]["win"]} for r in tested]
    return dict(deals=len(rows),drift=len(rows)-len(matched),losses=len(lost),tested=len(tested),
        branches=sum(len(r["trials"]) for r in tested),recovered=sum(bool(h) for h in hits),
        by_type=dict(Counter(k for h in hits for k in sorted(h))),credit=0)


def public(shard):
    check(0<=shard<16,"invalid shard")
    fixture=Path(os.environ["RESEARCH_FIXTURE"]).resolve()
    check(a.hashfile(fixture)==ht.FIXTURE,"public replay fixture required")
    ht.configure()
    with tempfile.TemporaryDirectory() as out:
        dm.register(a,os.environ["ROLAD_RUN"],out)
        ht.validate(a)
        net=a.Policy(fixture).model
        jobs=[]
        for slot in range(3):
            i=shard*3+slot
            for k in ht.ADDS:
                m=a.Match(dm.FOES[0],1,"trial-"+k)
                world=dm.order("public-recovery-v1",m.foe,1,i,a.DECK[m.foe],a.DECK[m.focus])
                jobs.append((m,world,i))
        rows=assess(jobs,net,[net],lambda:None,limit=3)
        s=summarize(rows)
        check(s["deals"]==15 and s["drift"]==0 and s["recovered"]<=s["tested"]<=s["losses"],
              "coverage drift")
        return dict(s,index=shard,engine=a.ENGINE,digest=a.fingerprint(rows))


if __name__=="__main__":
    print("RECOVERY "+json.dumps(public(int(sys.argv[1])),separators=(",",":")),flush=True)
