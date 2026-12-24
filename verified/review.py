"""Build blind tactical review packets from independent matched games. Never expose the actual future."""

import argparse
import json
import os
from pathlib import Path

import arena as a
from league import summarize


def describe(o, i):
    row = list(map(int, o["actions_"][0, i]))
    if row[5]:
        return "Finish selection"
    if row[7]:
        return ("", "Battle phase", "Main phase 2", "End phase")[row[7]]
    if row[10]:
        zone = row[10]
        side = "Opponent " if zone > 15 else ""
        zone = (zone - 1) % 15 + 1
        return side + (f"Monster zone {zone}" if zone <= 7 else f"Spell / Trap zone {zone - 7}")
    if row[8]:
        return (
            "",
            "Face-up attack",
            "Face-down attack",
            "Attack",
            "Face-up defense",
            "Face-up",
            "Face-down defense",
            "Face-down",
            "Defense",
        )[row[8]]
    extra = f" · effect {row[6]}" if row[6] > 1 else ""
    if row[9]:
        extra += f" · number {row[9]}"
    return a.label(o, i) + extra


def public_position(o):
    zones = ("unknown", "deck", "hand", "monster", "spell/trap", "graveyard", "banished", "extra")
    public = []
    for c in o["cards_"][0]:
        loc = int(c[2])
        if not loc or loc == 1:
            continue
        side = int(c[4])
        if side and loc in (2, 7):
            continue
        code = a.IDS.get(int(c[0]) * 256 + int(c[1]), 0)
        public.append(
            dict(
                player="opponent" if side else "self",
                area=zones[loc],
                slot=int(c[3]),
                position=int(c[5]),
                name=a.NAMES.get(code, "concealed"),
            )
        )
    g = o["global_"][0]
    return dict(
        turn=int(g[4]),
        phase_id=int(g[5]),
        lp=[int(g[j]) * 256 + int(g[j + 1]) for j in (0, 2)],
        counts=list(map(int, g[8:22])),
        field=public,
    )


def export(folder, out):
    summarize(folder)
    plan = json.loads((folder / "plan.json").read_text())
    rows = [json.loads(line) for line in (folder / "pairs.jsonl").read_text().splitlines()]
    write_packet(plan, rows, out)


def write_packet(plan, rows, out):
    """Render previously validated pairs, keeping choices and outcomes out of the HTML."""
    out.mkdir(parents=True, exist_ok=False)
    seen = set()
    with (out / "blind.jsonl").open("x") as sheet, (out / "private-key.jsonl").open("x") as key:
        for row in rows:
            foe, s, i, stress = row["key"]
            m = a.Match(foe, s)
            e, o, tp = a.fresh(m, a.deal(m, plan["split"], i, stress), "review")
            own = []
            for n, (left, right) in enumerate(zip(*(g["trace"] for g in row["arms"]), strict=False), 1):
                sig = a.view(o)
                a.require(
                    left[:3] == right[:3] and left[2] == sig and left[0] == tp, "divergent replay"
                )
                if left[3] != right[3]:
                    a.require(tp == s, "opponent changed before pilot")
                    if sig in seen:
                        break
                    seen.add(sig)
                    menu = [
                        dict(choice=j, label=describe(o, j), features=o["actions_"][0, j].tolist())
                        for j in a.legal(o)
                    ]
                    item = dict(
                        id=sig,
                        foe=foe,
                        seat=s,
                        position=public_position(o),
                        prior_own_choices=own,
                        options=menu,
                        category="",
                        acceptable=[],
                        critical_errors=[],
                        reason="",
                    )
                    print(a.canonical(item), file=sheet)
                    print(
                        a.canonical(dict(id=sig, picks=[left[3], right[3]], key=row["key"])), file=key
                    )
                    break
                if tp == s:
                    own.append(describe(o, left[3]))
                o, tp, done = a.step(e, left[3], tp, n)
                if done is not None:
                    break
    print("blind disagreement positions", len(seen))
    template = Path(__file__).with_name("review.html").read_text(encoding="utf8")
    data = [json.loads(l) for l in (out / "blind.jsonl").read_text().splitlines()]
    data.sort(key=lambda x: x["options"][0]["features"][3] == 11)
    (out / "review.html").write_text(
        template.replace("/*PACKET*/[]", json.dumps(data).replace("<", "\\u003c")), encoding="utf8"
    )


def grade(packet, responses):
    def keyed(p):
        rows = [json.loads(l) for l in p.read_text().splitlines()]
        a.require(len({x["id"] for x in rows}) == len(rows) > 0, "empty or duplicate review")
        return {x["id"]: x for x in rows}

    key = keyed(packet / "private-key.jsonl")
    sheet = keyed(packet / "blind.jsonl")
    graded = keyed(responses)
    a.require(key.keys() == sheet.keys() == graded.keys(), "incomplete review")
    hits = [0, 0]
    critical = [0, 0]
    for sig, x in key.items():
        r = graded[sig]
        good = set(r["acceptable"])
        bad = set(r["critical_errors"])
        menu = {v["choice"] for v in sheet[sig]["options"]}
        a.require(
            good
            and good <= menu
            and bad <= menu
            and not good & bad
            and r["reason"].strip()
            and r["category"].strip(),
            "invalid review",
        )
        for j, pick in enumerate(x["picks"]):
            hits[j] += int(pick in good)
            critical[j] += int(pick in bad)
    return dict(disagreements=len(key), acceptable=hits, critical=critical)


def gate(screen, confirmation):
    """An engineering qualification only. Deliberately has no write path to production weights."""
    summaries = [summarize(p) for p in (screen, confirmation)]
    plans = [json.loads((p / "plan.json").read_text()) for p in (screen, confirmation)]
    for plan, phase in zip(plans, ["screen", "confirmation"], strict=True):
        a.require(
            plan["split"] == phase and set(plan["decks"]) == set(a.OPPS), "missing phase or matchup"
        )
        a.require(len(set(plan["panel"])) >= 2 and len(set(plan["pilots"])) == 2, "insufficient pilots")
        a.require(set(plan["panel"]).isdisjoint(plan["pilots"]), "pilot used as its own opponent")
        a.require(plan["n"] >= 100, "insufficient samples per seat and opponent deck")
    a.require(
        all(plans[0][k] == plans[1][k] for k in ("pilots", "source", "assets", "stress")),
        "comparison drift",
    )
    a.require(set(plans[0]["panel"]).isdisjoint(plans[1]["panel"]), "confirmation panel reused")
    # Independent confirmatory games required even when development scores are strong.
    ok = all(min(s["lower"] for s in r["seats"]) > 0 for r in summaries)
    return dict(
        status="eligible for expert review" if ok else "hold",
        automatic_promotion=False,
        mastery_established=False,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("task", choices=["export", "grade", "gate"])
    p.add_argument("first", type=Path)
    p.add_argument("second", type=Path)
    k = p.parse_args()
    one, two = k.first.resolve(), k.second.resolve()
    if k.task == "grade":
        print(grade(one, two))
    else:
        a.init(os.environ["ROLAD_RUN"])
        if k.task == "export":
            export(one, two)
        else:
            print(gate(one, two))


if __name__ == "__main__":
    main()
