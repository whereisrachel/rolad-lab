"""Compact public replay receipts. Times and host names are excluded from equality."""
import hashlib
import json
import re

ROLES="OTOT"+"TOTO"+"OTOT"+"TTOO"
SUITE="public-replay-v1"
WIDTH=len(ROLES)
FIXTURE="fae03ce16f1d9951d5f44108be286a8c7a0400547fbc6eb56d03911c2b09c756"


def require(condition,message):
    if not condition:
        raise ValueError(message)


def spec(n):
    require(type(n) is int and 0<=n<WIDTH,"invalid validation shard")
    return 776+n,{"T":"tactics","O":"opponent"}[ROLES[n]]


def digest(obj):
    data=json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def receipt(r):
    n=r["shard"]
    index,role=spec(n)
    require((r["suite"],r["fixture"],r["index"],r["role"])==(SUITE,FIXTURE,index,role),"wrong fixture")
    require(r["oracle_games"]==8 and r["moves"]>0,"partial replay")
    for k,size in (("oracle",4),("deals",8),("decks",8)):
        require(len(r[k])==len(set(r[k]))==size and
                all(re.fullmatch("[0-9a-f]{64}",x) for x in r[k]),"invalid evidence")
    header=[SUITE,FIXTURE,n,index,role]
    return "validated-v1 %02d %s %s"%(n,digest(header+[r["oracle"]]),
        digest(header+[r["deals"],r["decks"],r["moves"]]))


def complete(rows):
    require(len(rows)==WIDTH and {r["shard"] for r in rows}==set(range(WIDTH)),"incomplete matrix")
    for k,size in (("oracle",4),("deals",8),("decks",8)):
        require(len({x for r in rows for x in r[k]})==WIDTH*size,"overlapping shards")
    return sorted(receipt(r) for r in rows)


if __name__=="__main__":
    import os,sys
    lines=[x[10:] for x in sys.stdin if x.startswith("VALIDATED ")]
    require(len(lines)==1,"missing or duplicate receipt")
    r=json.loads(lines[0])
    require(r["shard"]==int(sys.argv[1]),"wrong task")
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf8") as f:
        f.write("receipt="+receipt(r)+"\n")
