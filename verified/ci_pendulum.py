"""Public regression for alternate legal deck selections and replay consistency."""
import arena as a
import deck_matrix as dm
import deck_games as games
import proficiency_rules as rules
import paired_timing

SPELL=26237713
TARGETS=(17473466,70488851)


class Select:
    def __init__(self,target):
        self.target=target
        self.played=False
        self.point=None

    def __call__(self,o,rank,j):
        verb=lambda i:int(o["actions_"][0,i,4])
        if self.point is not None:
            return rank[0]
        if not self.played:
            for i in rank:
                if verb(i)==8 and a.card(o,i)==SPELL:
                    self.played=True
                    return i
        elif verb(rank[0])==0:
            codes={a.card(o,i) for i in rank if verb(i)==0}
            if set(TARGETS)<=codes<={*TARGETS,10266279}:
                act=next(i for i in rank if verb(i)==0 and a.card(o,i)==self.target)
                self.point=(j,a.view(o),act)
                return act
            self.played=False
        elif verb(rank[0])==8 or int(o["actions_"][0,rank[0],3])==1:
            self.played=False
        return rank[0]


def exercise(shard,net,guard):
    jobs=[]
    for index in range(10):
        seat=index//5
        foe=dm.FOES[index%5]
        match=a.Match(foe,seat,"trial-A")
        i=10*shard+index
        deal=dm.order("ci-pendulum-menu-v1",foe,seat,i,a.DECK[foe],a.DECK[match.focus])
        jobs.append((match,rules.opening(deal,seat,SPELL,i),i))
    def play(items,target):
        callbacks=[Select(target) for _ in items]
        results=games.play(items,net,[net],False,341,guard,callbacks)
        a.POOL.clear()
        return [(g.record,p.point) for g,p in zip(results,callbacks,strict=True)]
    base=play(jobs,TARGETS[0])
    idx=[i for i,(_,point) in enumerate(base) if point is not None]
    dm.check(idx,"missing selection coverage")
    alternates=play([jobs[i] for i in idx],TARGETS[1])
    for i,(y,q) in zip(idx,alternates,strict=True):
        x,p=base[i]
        dm.check(q and p[:2]==q[:2],"selection drift")
        paired_timing.verify(x,y,dict(step=p[0],old=p[2],new=q[2]))
    dm.check(a.core.engine_errors()==0,"engine error")
    print("PENDULUM",shard,len(jobs),len(idx),flush=True)
