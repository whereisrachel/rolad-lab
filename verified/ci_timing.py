"""Exercise paired scoring with real replay traces from the public regression fixture."""
import loss_probe
import paired_timing
import json,sys


def regression(*args,**kwargs):
    rows=assess(*args,**kwargs)
    checks=[]
    for row in rows:
        for change in row["trials"]:
            t=dict(change["point"],card=0,used=False,flip=True)
            checks.append(dict(base=row["base"],other=change["alt"],point=t))
    result=paired_timing.paired(checks,"flip")
    if result["changes"]!=len(checks) or result["after"]!=sum(x["other"]["win"] for x in checks):
        raise ValueError("paired replay scoring drift")
    return rows


if __name__=="__main__":
    assess=loss_probe.assess
    loss_probe.assess=regression
    print("RECOVERY "+json.dumps(loss_probe.public(int(sys.argv[1])),separators=(",",":")),flush=True)
