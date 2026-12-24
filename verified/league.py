"""Paired frozen opponents, auditable full-game replays. No promotion on training games."""

import argparse
import json
import math
import os
import statistics
import time
from pathlib import Path

import arena as a


def interval(deltas):
    n = len(deltas)
    a.require(n > 0, "empty sample")
    mean = statistics.mean(deltas)
    # Conservative two-sided Hoeffding for independent differences in [-1,1].
    rad = math.sqrt(2 * math.log(40) / n)
    return dict(
        n=n,
        advantage=mean,
        lower=max(-1, mean - rad),
        upper=min(1, mean + rad),
        better=deltas.count(1),
        worse=deltas.count(-1),
    )


def schedule(n, stress, opponents=a.OPPS):
    return [(opp, seat, i, stress) for i in range(n) for opp in opponents for seat in (0, 1)]


def validate(row, plan):
    match = a.Match(row["key"][0], row["key"][1])
    arms = row["arms"]
    a.require(len(arms) == 2 and row["config"] == a.fingerprint(plan), "wrong arms or config")
    a.require(row["opponent"] == plan["panel"][row["panel_index"]], "panel changed")
    for j, r in enumerate(arms):
        a.require(r["pilot"] == plan["pilots"][j] and r["win"] in (0, 1), "invalid result")
        a.require(
            r["moves"] == len(r["trace"])
            and 0 < r["moves"] < 1000
            and r["replay"] == a.fingerprint(r["trace"]),
            "incomplete replay",
        )
        a.require(r["reason"] in (-1, 0, 1), "bad terminal code")
        a.require(
            r["deal"] == a.fingerprint(a.deal(match, plan["split"], row["key"][2], row["key"][3])),
            "wrong deal",
        )
    a.require(arms[0]["trace"][0][:3] == arms[1]["trace"][0][:3], "opening drift")
    if plan["pilots"][0] == plan["pilots"][1]:
        a.require(arms[0] == arms[1], "A/A divergence")


def summarize(folder):
    plan = json.loads((folder / "plan.json").read_text())
    rows = [json.loads(x) for x in (folder / "pairs.jsonl").read_text().splitlines()]
    a.require(
        plan["assets"] == a.ASSETS and not (folder / "fault.json").exists(), "fault or asset drift"
    )
    expected = schedule(plan["n"], plan["stress"], plan["decks"])
    a.require([tuple(x["key"]) for x in rows] == expected, "unmatched, duplicate or reordered pairs")
    for idx, r in enumerate(rows):
        a.require(r["panel_index"] == (idx // 2) % len(plan["panel"]), "unexpected opponent")
        validate(r, plan)
    seat = []
    for s in range(2):
        q = [r["arms"] for r in rows if r["key"][1] == s]
        seat.append(
            dict(
                wins=[sum(pair[j]["win"] for pair in q) for j in (0, 1)],
                **interval([b["win"] - x["win"] for x, b in q]),
            )
        )
    result = dict(
        pairs=len(rows),
        seats=seat,
        first_weighted_delta=(2 * seat[0]["advantage"] + seat[1]["advantage"]) / 3,
        split=plan["split"],
        stress=plan["stress"],
        decision="descriptive only",
    )
    (folder / "summary.json").write_text(json.dumps(result, indent=2))
    return result


def series(folder, base, candidate, panel, n, split, stress=False, decks=a.OPPS, minutes=20):
    a.require(0 < n and len(panel) > 0 and len(set(decks)) == len(decks), "invalid schedule")
    a.require(split in ("smoke", "screen", "confirmation", "trial"), "bad split")
    folder.mkdir(parents=True, exist_ok=False)
    plan = dict(
        pilots=[base.id, candidate.id],
        panel=[p.id for p in panel],
        decks=list(decks),
        n=n,
        split=split,
        stress=stress,
        assets=a.ASSETS,
        version=1,
        source={p.name: a.hashfile(p) for p in Path(__file__).parent.glob("*.py")},
    )
    (folder / "plan.json").write_text(json.dumps(plan, indent=2))
    start = time.monotonic()
    try:
        with (folder / "pairs.jsonl").open("x") as out:
            for idx, key in enumerate(schedule(n, stress, decks)):
                foe, s, i, _ = key
                match = a.Match(foe, s)
                world = a.deal(match, split, i, stress)
                j = (idx // 2) % len(panel)
                opp = panel[j]
                arms = []
                for pilot in (base, candidate):
                    a.require(time.monotonic() - start < minutes * 60, "run budget exhausted")
                    pilots = [opp, opp]
                    pilots[s] = pilot
                    game = a.play(match, world, pilots)
                    game["pilot"] = pilot.id
                    arms.append(game)
                row = dict(
                    key=key, panel_index=j, opponent=opp.id, arms=arms, config=a.fingerprint(plan)
                )
                validate(row, plan)
                print(a.canonical(row), file=out, flush=True)
                print(
                    idx + 1,
                    foe,
                    s,
                    [x["win"] for x in arms],
                    round(time.monotonic() - start, 1),
                    flush=True,
                )
        return summarize(folder)
    except Exception as e:
        (folder / "fault.json").write_text(json.dumps(dict(error=str(e))))
        raise


def main():
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("incumbent", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("opponents", type=Path, nargs="+")
    p.add_argument("--n", type=int, default=1)
    p.add_argument("--split", default="smoke")
    p.add_argument("--minutes", type=float, default=15)
    p.add_argument("--stress", action="store_true")
    k = p.parse_args()
    output = k.output.resolve()
    paths = [x.resolve() for x in [k.incumbent, k.candidate, *k.opponents]]
    a.init(os.environ["ROLAD_RUN"])
    base, candidate, *panel = [a.Policy(x) for x in paths]
    print(series(output, base, candidate, panel, k.n, k.split, k.stress, minutes=k.minutes))


if __name__ == "__main__":
    main()
