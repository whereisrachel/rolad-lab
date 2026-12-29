"""Slot-matched deck interventions. No policy receives the slot order or RNG."""
from collections import Counter
from pathlib import Path
import random

ASH, IMPERM, VEILER = 14558127, 10045474, 97268402
DROPLET, GOLEM, BLANK = 24299458, 102380, 32274490
CUTS = (89558743,47222536,70488851,24461358)
LOCKED = (70405001,44001993,98684220,33599853,24749710,97462632,59400890)
ADDS = dict(A=(), B=(IMPERM,)*2, C=(IMPERM,)*2+(VEILER,)*2,
            D=(DROPLET,)*2+(GOLEM,)*2, E=(IMPERM,)*2+(DROPLET,)*2)
ARMS=(*ADDS,"N")
FOES=("o_elfnote","o_angelechy","o_ladritual","o_toon","o_typhoon")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def lists(main,extra):
    check(len(main)==53 and len(extra)==15 and main.count(ASH)==3 and main.count(IMPERM)==1,
          "wrong base list")
    out={}
    for arm in ARMS:
        cards=list(main)
        if arm=="N":
            cards=[BLANK if x==ASH else x for x in cards]
        else:
            for old,new in zip(CUTS,ADDS[arm]):
                cards[main.index(old)]=new
        check(len(cards)==53 and max(Counter(cards+list(extra)).values())<=3 and
              cards.count(ASH)==(0 if arm=="N" else 3) and
              all(x in cards or x in extra for x in LOCKED),"invalid deck")
        out[arm]=(tuple(cards),tuple(extra))
    check(len(set(out.values()))==6,"duplicate list")
    return out


def register(a,source,out):
    # Run once in a dedicated process. Never edit live decks, scripts or codes.
    import os
    source=Path(source).resolve()
    out=Path(out).resolve()
    check(out!=source and not out.is_relative_to(source),"private runtime required")
    decks=out/"decks"
    decks.mkdir(exist_ok=True,parents=True)
    originals={p.stem:a.read_deck(p) for p in (source/"decks").glob("*.ydk")}
    variants=lists(*originals[a.FOCUS])
    for name,(main,extra) in {**originals,**{"trial-"+k:v for k,v in variants.items()}}.items():
        content=["#created by ROLAD","#main",*main,"#extra",*extra,"!side"]
        (decks/(name+".ydk")).write_text("\n".join(map(str,content))+"\n",encoding="utf8")
    lines=(source/"code_list_ours.txt").read_text().splitlines()
    ids=[int(x.split()[0]) for x in lines]
    used={card for zones in originals.values() for zone in zones for card in zone}
    check(len(set(ids))==len(ids),"duplicate codes")
    for slot,card in [(123,DROPLET),(124,BLANK)]:
        j=ids.index(card)
        check(j>=998 and ids[slot-1] not in used,"unstable or occupied slot")
        lines[slot-1],lines[j]=lines[j],lines[slot-1]
    for code in (IMPERM,ASH,VEILER,DROPLET,GOLEM):
        check((source/"script"/f"c{code}.lua").is_file(),"missing card script")
    # Native initialization reads Lua relative to its working directory.
    # Stage the startup libraries and every scripted card in the registry
    # before initialization. All later lookups use the full source directory.
    scripts=out/"script"
    scripts.mkdir(exist_ok=True)
    required=used|{c for zones in variants.values() for zone in zones for c in zone}
    names={"constant.lua","utility.lua","procedure.lua"}
    names.update(f"c{c}.lua" for c in required if (source/"script"/f"c{c}.lua").is_file())
    for name in sorted(names):
        payload=(source/"script"/name).read_bytes()
        target=scripts/name
        if not target.exists():
            target.write_bytes(payload)
        check(target.read_bytes()==payload,"changed Lua script")
    check({x.name for x in scripts.iterdir()}==names,"unexpected script")
    (out/"code_list_ours.txt").write_text("\n".join(lines)+"\n")
    a.init(out)
    os.chdir(source)
    check(a.IDS[123]==DROPLET and a.IDS[124]==BLANK,"wrong private mapping")
    for arm,(main,extra) in variants.items():
        check(a.DECK["trial-"+arm]==main and a.read_deck(decks/f"trial-{arm}.ydk")== (main,extra),
              "registration mismatch")
    return originals,variants


def schedule(stage,batch):
    # Each batch of twenty covers both seats. Holdouts are natural and unfiltered.
    if stage=="train":
        panel=[(FOES[0],1)]*6+[(FOES[1],1)]*4
        panel+=[(FOES[2+(batch+i)%3],1) for i in range(4)]
        panel+=[(FOES[(batch+i)%5],0) for i in range(6)]
    elif stage=="test":
        panel=[(FOES[0],1)]*10+[(FOES[1+batch%4],1)]
        panel+=[(f,1) for f in FOES[1:]]+[(f,0) for f in FOES]
    else:
        check(stage=="control","invalid stage")
        panel=[(f,s) for f in FOES for s in (0,1)]*2
    return [(f,s,batch*20+i) for i,(f,s) in enumerate(panel)]


def order(stage,foe,seat,i,other,own,salt="main"):
    # Shared slot IDs preserve all common cards, including duplicate copies.
    rng=random.Random(f"rolad-decks-01/{stage}/{foe}/{seat}/{i}")
    slots=list(range(53))
    enemy=list(other)
    rng.shuffle(slots)
    rng.shuffle(enemy)
    seed=rng.randrange(1,2**31)
    if salt=="tail":
        tail=slots[6:]
        random.Random(f"tail/{i}").shuffle(tail)
        slots=slots[:6]+tail
    elif salt=="replica":
        # Different file order, same labeled slots and therefore identical deal.
        own=own[::-1]
        slots=[52-x for x in slots]
    else:
        check(salt=="main","unknown order")
    decks=[tuple(enemy),tuple(enemy)]
    decks[seat]=tuple(own[j] for j in slots)
    return tuple(decks),seed
