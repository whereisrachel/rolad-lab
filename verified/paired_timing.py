"""One binary decision per deal. Predictions must precede the alternate replay."""
import math


def vote(neighbors, default):
    # A tie in similarity is broken by the original training order.
    nearest=sorted(neighbors,key=lambda x:-x[0])[:5]
    if len(nearest)<5:
        return default
    yes=sum(label for _,label in nearest)
    return True if yes>=4 else False if yes<=1 else default


def verify(base,other,t):
    j=t["step"]
    x,y=(bytes.fromhex(r["actions"]) for r in (base,other))
    if not (base["deal"]==other["deal"] and 0<=j<min(len(x),len(y))
            and x[:j]==y[:j] and x[j]==t["old"]!=t["new"]==y[j]):
        raise ValueError("unmatched continuation")


def preferences(batch):
    if batch["split"]!="practice":
        raise ValueError("training data only")
    for row in batch["rows"]:
        t=row["point"]
        if t:
            x,y=row["base"],row["other"]
            verify(x,y,t)
            if x["win"]!=y["win"]:
                yield [t["card"],row["state"],bool(x["win"])==t["used"]]


def paired(rows,key,final=False):
    before=gains=losses=changes=0
    cards={}
    for row in rows:
        x,t=row["base"],row["point"]
        before+=x["win"]
        if not t:
            continue
        s=cards.setdefault(str(t["card"]),dict(offered=0,changes=0,gains=0,losses=0))
        s["offered"]+=1
        if t[key]==t["used"]:
            continue
        y=row["other"]
        verify(x,y,t)
        changes+=1
        s["changes"]+=1
        if x["win"]<y["win"]:
            gains+=1
            s["gains"]+=1
        elif x["win"]>y["win"]:
            losses+=1
            s["losses"]+=1
    out=dict(before=before,after=before+gains-losses,changes=changes,gains=gains,losses=losses,cards=cards)
    if final:
        n=gains+losses
        out["p_two_sided"]=min(1.,2*sum(math.comb(n,k) for k in range(min(gains,losses)+1))/2**n)
    return out
