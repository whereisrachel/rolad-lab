"""Local, fixed-schedule paired trials. All rerouting must be declared before dealing."""

import argparse
import json
import math
import os
import time
from pathlib import Path

import arena as a
from pool import average
from search import Budget, State, evaluate


def board_play(match, world, models, budget):
    opening = tuple(world[0][match.seat][:5])
    history = []
    probes = []

    def choose(tp, o, rank, logits):
        if tp != match.seat:
            return rank[0]
        act = rank[0]
        if (
            not probes
            and int(o["global_"][0, 4]) == 2
            and int(o["actions_"][0, act, 3]) == 1
            and len(rank) > 1
        ):
            state = State.observe(match, tp, opening, history, o)
            res = evaluate(state, models, budget)
            res.update(baseline=act, step=len(history))
            if res["choice"] is not None:
                scores = [r["mean"] for r in res["scores"]]
                if max(scores) - scores[0] > 0.12 and all(
                    row[scores.index(max(scores))] >= row[0] for row in res["rows"]
                ):
                    act = res["choice"]
            res["played"] = act
            probes.append(res)
        history.append((a.view(o), act))
        return act

    return a.play(match, world, models, choose), probes


def contrast(pairs):
    n = len(pairs)
    a.require(n > 0 and all(v in (0, 1) for pair in pairs for v in pair), "bad outcomes")
    wins = [sum(x) for x in zip(*pairs, strict=True)]
    gains = sum(x < y for x, y in pairs)
    losses = sum(x > y for x, y in pairs)
    d = gains + losses
    p = min(1.0, 2 * sum(math.comb(d, i) for i in range(min(gains, losses) + 1)) / (2**d))
    return dict(
        n=n,
        wins=wins,
        gains=gains,
        losses=losses,
        ties=n - d,
        delta=(wins[1] - wins[0]) / n,
        paired_two_sided=p,
    )


def schedule(plan):
    a.require(
        1 <= plan["n"] <= 500 and len(plan["routes"]) == len(a.OPPS) and plan["split"], "bad schedule"
    )
    for i in range(plan["n"]):
        for j, f in enumerate(a.OPPS):
            routes = plan["routes"][f]
            a.require(
                len(routes) == 3
                and all(len(r) > 0 and set(r) <= plan["models"].keys() for r in routes),
                "unknown model",
            )
            yield (f, i), [r[(i * len(a.OPPS) + j) % len(r)] for r in routes]


def verify(match, world, game):
    a.require(
        game["deal"] == a.fingerprint(world) and game["replay"] == a.fingerprint(game["trace"]),
        "corrupt trace",
    )
    e, o, tp = a.fresh(match, world, "verify")
    end = None
    for n, (side, turn, sig, act, label) in enumerate(game["trace"], 1):
        a.require(
            end is None and side == tp and turn == int(o["global_"][0, 4]) and a.view(o) == sig,
            "state drift",
        )
        a.require(act in a.legal(o, tp == match.seat) and a.label(o, act) == label, "action drift")
        o, tp, end = a.step(e, act, tp, n)
    a.require(
        end is not None
        and game["moves"] == len(game["trace"])
        and game["win"] == int(end[0] == match.seat)
        and game["reason"] == end[1],
        "terminal drift",
    )


def load(plan, root):
    players = {}
    for key, entries in plan["models"].items():
        paths = [root / x for x in entries]
        a.require(
            entries and all(a.hashfile(root / x) == h for x, h in entries.items()), "checkpoint drift"
        )
        players[key] = a.Policy(paths[0]) if len(paths) == 1 else average(paths)
    return players


def validate(plan, rows):
    a.require(a.ASSETS == plan["assets"], "runtime changed")
    expected = list(schedule(plan))
    a.require(len(rows) == len(expected), "incomplete sample")
    table = {}
    for row in rows:
        key = tuple(row["key"])
        a.require(key not in table and row["plan"] == a.fingerprint(plan), "duplicate or foreign pair")
        table[key] = row
    results = []
    coverage = [0, 0, 0, 0]
    for key, ids in expected:
        r = table[key]
        a.require(ids == r["routes"] and len(r["arms"]) == 4, "route mismatch")
        f, i = key
        m = a.Match(f, 1)
        w = a.deal(m, plan["split"], i)
        for g in r["arms"]:
            verify(m, w, g)
        if ids[0] == ids[1]:
            a.require(r["arms"][0] == r["arms"][1], "opponent A/A drift")
        if ids[2] == plan["base"]:
            a.require(r["arms"][1] == r["arms"][2], "pilot A/A drift")
        probes = r["probes"]
        a.require(len(probes) <= 1, "extra search")
        diff = False
        if probes:
            probe = probes[0]
            coverage[0] += 1
            coverage[1] += int(probe["choice"] is not None)
            coverage[2] += int(probe["accepted"] > 0)
            a.require(
                probe["distinct_hands"] == probe["accepted"]
                and probe["attempts"] <= plan["budget"]["attempts"],
                "sampling drift",
            )
            for arm, field in [(2, "baseline"), (3, "played")]:
                t = [x for x in r["arms"][arm]["trace"] if x[0] == 1][probe["step"]]
                a.require(t[1:4] == [2, probe["view"], probe[field]], "search drift")
            diff = probe["baseline"] != probe["played"]
            if diff:
                a.require(
                    probe["played"] == probe["choice"]
                    and probe["accepted"] == plan["budget"]["worlds"],
                    "unsupported override",
                )
                coverage[3] += 1
        if not diff:
            a.require(r["arms"][2] == r["arms"][3], "unexplained divergence")
        results.append((f, *[g["win"] for g in r["arms"]]))
    a.require(a.core.engine_errors() == 0, "engine fault")

    def panel(f):
        match = [z for z in results if f == z[0] or not f]
        return dict(
            opponent=contrast([(1 - x, 1 - y) for _, x, y, _, _ in match]),
            player=contrast([(y, z) for _, _, y, _, z in match]),
            routing=contrast([(y, q) for _, _, y, q, _ in match]),
            search=contrast([(q, z) for _, _, _, q, z in match]),
        )

    return dict(
        overall=panel(None),
        by_deck={f: panel(f) for f in a.OPPS},
        coverage=dict(
            zip(["attempted", "supported", "at_least_one", "changed"], coverage, strict=True)
        ),
        games=4 * len(rows),
        moves=sum(g["moves"] for r in rows for g in r["arms"]),
        plan=a.fingerprint(plan),
        split=plan["split"],
        automatic_promotion=False,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--shard", type=int)
    k = p.parse_args()
    folder = k.folder.resolve()
    plan = json.loads((folder / "plan.json").read_text())
    a.init(os.environ["ROLAD_RUN"])
    a.require(plan["assets"] == a.ASSETS and 1 <= plan["workers"] <= 8, "asset or worker mismatch")
    a.require(
        plan["code"]
        == {
            f: a.hashfile(Path(__file__).with_name(f))
            for f in ("arena.py", "paired.py", "pool.py", "search.py")
        },
        "code drift",
    )
    if k.shard is None:
        rows = [
            json.loads(line)
            for j in range(plan["workers"])
            for line in (folder / f"part-{j}.jsonl").read_text().splitlines()
        ]
        result = validate(plan, rows)
        with (folder / "result.json").open("x") as out:
            json.dump(result, out, indent=2)
        print(result["overall"])
        return
    a.require(0 <= k.shard < plan["workers"], "bad shard")
    models = load(plan, Path(os.environ["ROLAD_CK"]))
    base = models[plan["base"]]
    start = time.monotonic()
    with (folder / f"part-{k.shard}.jsonl").open("x") as out:
        for idx, (key, ids) in enumerate(schedule(plan)):
            if idx % plan["workers"] != k.shard:
                continue
            a.require(time.monotonic() - start < 900, "budget exhausted")
            f, i = key
            match = a.Match(f, 1)
            w = a.deal(match, plan["split"], i)
            old, new, challenger = [models[r] for r in ids]
            arms = [
                a.play(match, w, [foe, me]) for foe, me in [(old, base), (new, base), (new, challenger)]
            ]
            game, probes = board_play(match, w, [new, challenger], Budget(**plan["budget"]))
            arms.append(game)
            print(
                a.canonical(
                    dict(key=key, plan=a.fingerprint(plan), routes=ids, arms=arms, probes=probes)
                ),
                file=out,
                flush=True,
            )
            print(idx, f, round(time.monotonic() - start, 2), flush=True)


if __name__ == "__main__":
    main()
