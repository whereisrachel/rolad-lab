"""Scheduling and short circuits. The original rules remain the acceptance authority."""
import proficiency_rules as rules
from deck_matrix import check


def consistent(history,intact):
    return all(len(intact[k])==n and abs(sum(intact[k])-sum(history[-1][k]))<=.055*n
               for k,n in (("overall",rules.PANEL),("elf",rules.PANEL//2)))


def confirm(history,arm,evaluate,outcomes,cards):
    if not rules.stable(history):
        return None
    tag=history[-1]
    name="confirm-"+str(tag["games"])
    intact=outcomes(evaluate(name))
    check(intact["panel"]!=tag["panel"],"reused development panel")
    if not consistent(history,intact):
        return None
    weak=outcomes(evaluate(name,"weak"))
    check(weak["panel"]==intact["panel"],"unpaired weak control")
    if any(rules.change(weak[k],intact[k])["low"]<=0 for k in ("overall","elf")):
        return None
    probes={}
    for key in rules.requirements(arm):
        probes[key]=cards(key)
        if not rules.card_pass(probes[key]):
            return None
    result=dict(games=tag["games"],weights=tag["weights"],**intact,weak_overall=weak["overall"],
                weak_elf=weak["elf"],cards=probes)
    check(rules.passes(arm,history,result),"inconsistent qualification")
    return result


def possible(offers,uses,gains,losses,deals):
    # Even if every remaining pivot uses the card and beats the alternative,
    # an impossible check cannot recover. Never grant a pass on partial data.
    remaining=rules.OPPORTUNITIES-offers
    check(0<=remaining<=rules.OPPORTUNITIES and 0<=uses<=offers and
          0<=gains<=offers and 0<=losses<=offers-gains,"probe counts")
    return remaining<=800-deals and rules.card_pass(dict(offers=rules.OPPORTUNITIES,
        used=uses+remaining,changed=rules.OPPORTUNITIES,alt_gains=gains,alt_losses=losses+remaining))


def worker_limit(report):
    base=report["one_worker_gpu"]
    check(base>0,"missing baseline")
    best=1
    peak=0
    for n,row in enumerate(report["tests"],2):
        check(row["workers"]==n and n<=4 and row["weight"]==report["tests"][0]["weight"]
              and row["trace"]==report["tests"][0]["trace"],"benchmark drift")
        if row["updates"]<4 or row["gpu"]<base*.95:
            break
        if row["estimated_per_hour"]>peak:
            best=n
            peak=row["estimated_per_hour"]
    return best


def throttle(cap,current,baseline,rate,healthy):
    check(1<=current<=cap<=4 and baseline>0,"bad concurrency")
    if rate<baseline*.95:
        return max(1,current-1),0
    if rate>=baseline*.99:
        healthy+=1
        if healthy>=2:
            return min(cap,current+1),0
        return current,healthy
    return current,0
