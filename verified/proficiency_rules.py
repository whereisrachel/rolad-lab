"""Predeclared within-list tests. Never compare two different decks here."""
from math import sqrt
import random
import deck_matrix as dm
from deck_matrix import check

PARENTS=(116,70)
SHARED=10000
MARKS=(400,10000,20000,30000,40000,50000,75000,100000,125000,150000,175000,200000,225000,250000)
PANEL=2000
OPPORTUNITIES=100
CARDS={k:tuple(dict.fromkeys((dm.ASH,dm.IMPERM,*v))) for k,v in dm.ADDS.items()}
CARDS["N"]=(dm.IMPERM,)
# Activate or wait and play a different subsequent choice after committing.
def requirements(arm):
    return [f"{code}-{kind}" for code in CARDS[arm]
            for kind in (("timing","follow") if code in (dm.DROPLET,dm.GOLEM) else ("timing",))]


def shared_slots(batch):
    # Twenty parallel games, four for each list. Every list receives the
    # same twenty orders exactly once per five consecutive batches.
    arms=tuple(dm.ADDS)
    return [arms[(i+batch)%5] for i in range(20)]


def change(left,right):
    check(len(left)==len(right)>0 and all(v in (0,1) for x in (left,right) for v in x),
          "invalid paired outcomes")
    n=len(left)
    ds=[y-x for x,y in zip(left,right)]
    delta=sum(ds)/n
    # Conservative paired normal approximation with a small continuity allowance.
    radius=1.96*sqrt(sum(d*d for d in ds)+1)/n
    return dict(n=n,delta=delta,low=delta-radius,high=delta+radius)


def stable(history):
    if len(history)<3:
        return False
    rows=history[-3:]
    for r in rows:
        check(len(r["overall"])==PANEL and len(r["elf"])==PANEL//2 and
              len(r["first"])==PANEL//4,"incomplete proficiency panel")
    if rows[0]["games"]<10000:
        return False
    k=MARKS.index(rows[0]["games"])
    check(tuple(r["games"] for r in rows)==MARKS[k:k+3] and
          len({r["weights"] for r in rows})==3 and len({r["panel"] for r in rows})==1,
          "duplicate, missing or unmatched checkpoint")
    for key,tol in (("overall",.035),("elf",.05),("first",.06)):
        for i,j in ((0,1),(1,2),(0,2)):
            band=change(rows[i][key],rows[j][key])
            if band["low"] < -tol or band["high"] > tol:
                return False
    return True


def card_pass(row):
    # First differing action must be attributable to the card probe.
    n=row["offers"]
    if n<OPPORTUNITIES or row["used"]<10 or row["changed"]!=n:
        return False
    gains,losses=row["alt_gains"],row["alt_losses"]
    check(0<=gains<=n and 0<=losses<=n-gains and row["used"]<=n,"bad probe counts")
    # Require a one-sided 95% Wilson upper bound on recoverable losses <=10%.
    p=gains/n
    z=1.645
    upper=(p+z*z/(2*n)+z*sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n)
    return upper<=.10 and gains<=losses+2


def passes(arm,history,confirmation):
    if not stable(history) or not confirmation:
        return False
    if (confirmation["weights"]!=history[-1]["weights"] or confirmation["games"]!=history[-1]["games"]
        or confirmation["panel"]==history[-1]["panel"]):
        return False
    # The intact pilot must beat a deliberately degraded copy on fresh hands.
    for key,n in (("overall",PANEL),("elf",PANEL//2)):
        intact=confirmation[key]
        weak=confirmation["weak_"+key]
        if len(intact)!=n or change(weak,intact)["low"]<=0:
            return False
        # Fresh outcomes must remain consistent with the development estimate.
        if abs(sum(intact)-sum(history[-1][key]))>.055*n:
            return False
    return all(k in confirmation["cards"] and card_pass(confirmation["cards"][k])
               for k in requirements(arm))


def eligible(entries):
    expected={(p,arm) for p in PARENTS for arm in dm.ARMS}
    check(set(entries)==expected,"missing specialist or starting checkpoint")
    digests=set()
    for (p,arm),r in entries.items():
        check(r["parent"]==p and r["arm"]==arm and r["shared_games"]==SHARED and
              passes(arm,r["history"],r["confirmation"]),"proficiency unproven")
        digest=r["history"][-1]["weights"]
        check(digest not in digests,"duplicate specialist")
        digests.add(digest)
    return True


def opening(w,seat,code,i):
    decks,seed=w
    cards=list(decks[seat])
    if code not in cards[:5]:
        j=cards.index(code)
        pos=i%5
        cards[pos],cards[j]=cards[j],cards[pos]
    out=list(decks)
    out[seat]=tuple(cards)
    return tuple(out),seed


def check_probe(base,alt,left,right):
    check(base.pivot==alt.pivot and base.used==alt.used,"probe decision drift")
    if base.pivot is None:
        check(left==right,"unrelated action drift")
        return False
    j,_,x,y=base.pivot
    check(left[:j]==right[:j] and left[j]==x and right[j]==y and x!=y,"wrong intervention")
    return True


class Probe:
    """Only the acting player's masked observation and legal menu are available."""
    def __init__(self,code=0,kind="timing",alternate=False,weak_seed=None):
        self.code,self.kind,self.alternate=code,kind,alternate
        self.rng=None if weak_seed is None else random.Random(weak_seed)
        self.used=False
        self.pivot=None
        self.committed=None

    def __call__(self,o,rank,j):
        import arena as a
        chosen=rank[0]
        menu=o["actions_"][0]
        turn=int(o["global_"][0,4])
        if len(rank)<2 or int(menu[chosen,3]) in (11,13):
            return chosen
        if self.rng is not None:
            return self.rng.choice(rank) if self.rng.random()<.35 else chosen
        if self.pivot is not None or turn>2:
            return chosen
        if self.kind=="follow" and self.committed==turn:
            # The next non-placement choice after spending this card. This can
            # be a cost/tribute decision, a target or a continuation action.
            other=rank[1]
        else:
            options=[x for x in rank if int(menu[x,4]) in (3,8) and a.card(o,x)==self.code]
            if not options:
                return chosen
            if self.code in (dm.ASH,dm.IMPERM,dm.VEILER) and turn!=1:
                return chosen
            self.used=chosen in options
            if self.kind=="follow":
                if self.used:
                    self.committed=turn
                return chosen
            if self.code in (dm.ASH,dm.IMPERM,dm.VEILER):
                alternatives=[x for x in rank if int(menu[x,4])==9]
                if not alternatives or (not self.used and chosen not in alternatives):
                    return chosen
            else:
                alternatives=[x for x in rank if x not in options]
            if not alternatives:
                return chosen
            other=alternatives[0] if self.used else options[0]
        self.pivot=(j,a.view(o),chosen,other)
        return other if self.alternate else chosen
