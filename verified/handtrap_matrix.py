"""Isolated hand-trap study and public, zero-credit mechanical checks."""
from pathlib import Path
from math import comb
import json
import os
import sys
import tempfile
import deck_matrix as dm

DROLL, OGRE, FUWALOS = 94145021, 59438930, 42141493
TRAPS = (dm.ASH,dm.IMPERM,FUWALOS,dm.VEILER,DROLL,OGRE)
COMMON_CUTS=(89558743,47222536,70488851)
OPTIONAL_CUTS=(24461358,26237713,34541940,37279096)
PAIRS = (dm.IMPERM,)*2
ADDS = {"A":(), "B":PAIRS+(dm.VEILER,), "C":PAIRS+(dm.VEILER,)*2,
        "D":PAIRS+(DROLL,)*2, "E":PAIRS+(OGRE,)*2}
FIXTURE = "fae03ce16f1d9951d5f44108be286a8c7a0400547fbc6eb56d03911c2b09c756"
ORDER = dm.order
LISTS = dm.lists


def lists(main,extra):
    base=list(main)
    dm.check(FUWALOS not in base,"unexpected base")
    for card in COMMON_CUTS:
        base[main.index(card)]=FUWALOS
    variants=LISTS(tuple(base),extra)
    dm.check(all(cards.count(FUWALOS)==3 for cards,_ in variants.values()),"Fuwalos count")
    return variants


def order(stage,*args,**kwargs):
    return ORDER("handtraps-01/"+stage,*args,**kwargs)


def configure():
    # Only in a separate interpreter, before the native registry is opened.
    import arena as a
    import deck_games as games
    dm.check(not hasattr(a,"DECK") and dm.order is ORDER,"registry already in use")
    dm.ADDS=ADDS.copy()
    dm.CUTS=OPTIONAL_CUTS
    dm.lists=lists
    dm.order=order
    games.TRAPS=TRAPS


def validate(a):
    original=a.DECK["trial-A"]
    base=list(a.DECK[a.FOCUS])
    for card in COMMON_CUTS:
        base[base.index(card)]=FUWALOS
    dm.check(list(original)==base and tuple(dm.ADDS)==tuple(ADDS),"wrong reference")
    dm.check(all(a.DECK["trial-"+k].count(FUWALOS)==3 for k in dm.ARMS),"Fuwalos drift")
    for k,extra in ADDS.items():
        cards=a.DECK["trial-"+k]
        expected=list(original)
        for old,new in zip(dm.CUTS,extra):
            expected[original.index(old)]=new
        dm.check(list(cards)==expected and len(cards)==53 and
                 sum(cards.count(x) for x in TRAPS)==7+len(extra),"incorrect hand trap slots")
    dm.check(all((Path(os.environ["ROLAD_RUN"])/"script"/f"c{x}.lua").is_file()
                 for x in TRAPS),"missing hand trap script")


def odds(n):
    return [comb(n,j)*comb(53-n,5-j)/comb(53,5) for j in range(6)]


class Observe:
    def __init__(self,a):
        self.a=a
        self.offered=set()

    def __call__(self,obs,rank,step):
        if int(obs["global_"][0,4])==1 and len(rank)>1:
            menu=obs["actions_"][0]
            for act in rank:
                if int(menu[act,4]) in (3,8):
                    code=self.a.card(obs,act)
                    if code in TRAPS:
                        self.offered.add(code)
        return rank[0]


def public(index,platform):
    import arena as a
    import deck_games as games
    dm.check(platform in ("ci","arm","pc") and 0<=index<2048,"unexpected check")
    configure()
    fixture=Path(os.environ["RESEARCH_FIXTURE"]).resolve()
    dm.check(a.hashfile(fixture)==FIXTURE,"public fixture required")
    with tempfile.TemporaryDirectory() as out:
        dm.register(a,os.environ["ROLAD_RUN"],out)
        validate(a)
        pilot=a.Policy(fixture).model
        width=20 if platform=="ci" else 4
        counts={k:[0,0,0] for k in ADDS}
        digests=[]
        for offset in range(0,width,4):
            jobs=[]
            for i in range(offset,offset+4):
                slot=index*width+i
                enemies=set()
                for arm in ADDS:
                    m=a.Match(dm.FOES[0],1,"trial-"+arm)
                    world=order("public-"+platform,m.foe,1,slot,a.DECK[m.foe],a.DECK[m.focus])
                    enemies.add(a.fingerprint([world[0][0],world[1]]))
                    jobs.append((m,world,slot))
                dm.check(len(enemies)==1,"unpaired opponent")
            probes=[Observe(a) for _ in jobs]
            runs=games.play(jobs,pilot,[pilot],False,217,lambda:None,probes)
            for (m,world,slot),g,probe in zip(jobs,runs,probes,strict=True):
                row=g.record
                dm.check(row["deal"]==a.fingerprint(world) and row["i"]==slot and
                         row["foe"]==dm.FOES[0] and row["seat"]==1,"unbound deal")
                hand=set(row["hand"]) & set(TRAPS)
                s=counts[m.focus[-1]]
                s[0]+=1
                s[1]+=int(bool(hand))
                s[2]+=int(bool(hand & probe.offered))
                digests.append(row["digest"])
            a.POOL.clear()
        dm.check(a.core.engine_errors()==0 and len(digests)==width*5,"incomplete replay")
        return dict(index=index,platform=platform,counts=counts,credit=0,
                    digest=a.fingerprint(digests),engine=a.ENGINE)


if __name__=="__main__":
    print("HANDTRAPS "+json.dumps(public(int(sys.argv[1]),sys.argv[2]),separators=(",",":")),flush=True)
