"""Full games, optional re-planning, A/A, reshuffles and matched one-card swaps.
Open lists only. Never labels a list as better or computes a mastery score.
"""

import argparse
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import arena as a
from league import interval
from search import Budget, Planner


def variant(match, world, name, mode, index):
    orders, seed = world
    seat = match.seat
    own = orders[seat]
    after = a.DECK[name]
    new = list(own)
    if mode == "swap":
        minus = list((Counter(own) - Counter(after)).elements())
        plus = list((Counter(after) - Counter(own)).elements())
        a.require(len(minus) == len(plus) == 1, "one fixed-size substitution required")
        rng = random.Random(f"substitution-{index}-{seat}-{match.foe}")
        new[rng.choice([i for i, c in enumerate(own) if c == minus[0]])] = plus[0]
    elif mode == "reshuffle":
        new = list(a.shuffle(own, random.Random(f"reshuffle-{index}-{seat}-{match.foe}"), own[:5]))
    else:
        a.require(mode in ("identity", "search"), "unknown mode")
    a.require(Counter(new) == Counter(after), "list mismatch")
    return tuple(tuple(new) if j == seat else v for j, v in enumerate(orders)), seed


def game(match, world, players, limit, budget):
    planners = [Planner(match, j, world[0][j][:5], players, budget, limit) for j in range(2)]

    def choose(tp, o, rank, logits):
        return planners[tp].choose(o, rank)

    r = a.play(match, world, players, choose if limit else None)
    r["decisions"] = [p.decisions for p in planners]
    return r


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("pilot", type=Path)
    p.add_argument("opponent", type=Path)
    p.add_argument("--mode", choices=["identity", "reshuffle", "swap", "search"], default="identity")
    p.add_argument("--list", default=a.FOCUS)
    p.add_argument("--variant-weights", type=Path)
    p.add_argument("--stress", action="store_true")
    p.add_argument("--foe", choices=a.OPPS, default=a.OPPS[0])
    p.add_argument(
        "--cycles", type=int, default=1, help="Each cycle plays two first and one second pair"
    )
    p.add_argument("--limit", type=int, default=0, help="Max attempted decisions per side, 0 is greedy")
    p.add_argument("--worlds", type=int, default=4)
    p.add_argument("--depth", type=int, default=0)
    p.add_argument("--minutes", type=int, default=15)
    k = p.parse_args()
    folder = k.out.resolve()
    paths = [x.resolve() for x in (k.pilot, k.variant_weights or k.pilot, k.opponent)]
    a.require(
        1 <= k.cycles <= 10000
        and 0 <= k.limit <= 1000
        and 1 <= k.minutes <= 120
        and 2 <= k.worlds <= 64
        and 0 <= k.depth <= 999,
        "invalid budget",
    )
    a.require(k.mode == "swap" or (not k.variant_weights and k.list == a.FOCUS), "unexpected variant")
    a.require(k.mode != "search" or k.limit > 0, "missing search budget")
    a.init(os.environ["ROLAD_RUN"])
    left, right, foe = [a.Policy(x) for x in paths]
    a.require(k.list in a.DECK, "variant must already be installed in this isolated runtime")

    def extra(name):
        return Counter(a.read_deck(a.RUN / "decks" / (name + ".ydk"))[1])

    a.require(extra(k.list) == extra(a.FOCUS), "different Extra Deck")
    budget = Budget(k.worlds, 3, k.worlds * 4, k.depth)
    folder.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    config = dict(
        assets=a.ASSETS,
        mode=k.mode,
        models=[left.id, right.id, foe.id],
        lists=[a.FOCUS, k.list, k.foe],
        stress=k.stress,
        limit=k.limit,
        cycles=k.cycles,
        minutes=k.minutes,
        search=vars(budget),
        source={p.name: a.hashfile(p) for p in Path(__file__).parent.glob("*.py")},
    )
    (folder / "plan.json").write_text(a.canonical(config))
    diff = []
    used = [0, 0]
    with (folder / "games.jsonl").open("x") as log:
        for i in range(k.cycles * 3):
            s = int(i % 3 == 2)
            l = a.Match(k.foe, s)
            r = a.Match(k.foe, s, k.list)
            w = a.deal(l, "playtest", i, k.stress)
            z = variant(l, w, k.list, k.mode, i)
            pair = []
            for j, (m, world, pilot) in enumerate([(l, w, left), (r, z, right)]):
                a.require(time.monotonic() - start < 60 * k.minutes, "incomplete run, time limit")
                pilots = [foe, foe]
                pilots[s] = pilot
                # Search comparison changes ROLAD's budget only. Both pilots see open deck lists.
                if k.mode == "search":
                    actor = Planner(m, s, world[0][s][:5], pilots, budget, k.limit if j else 0)
                    result = a.play(
                        m,
                        world,
                        pilots,
                        lambda tp, o, rank, logits, actor=actor: (
                            actor.choose(o, rank) if tp == actor.side else rank[0]
                        ),
                    )
                    result["decisions"] = [actor.decisions]
                else:
                    result = game(m, world, pilots, k.limit, budget)
                used[j] += sum(d["choice"] is not None for side in result["decisions"] for d in side)
                pair.append(result)
            if k.mode == "identity":
                a.require(pair[0] == pair[1], "identity failure")
            diff.append(pair[1]["win"] - pair[0]["win"])
            print(a.canonical(dict(index=i, seat=s, arms=pair)), file=log, flush=True)
    if k.limit:
        a.require(used[1] > 0, "no search coverage")
    result = dict(
        delta=interval(diff),
        first=interval([x for i, x in enumerate(diff) if i % 3 != 2]),
        second=interval(diff[2::3]),
        searched=used,
        status="diagnostic only",
    )
    print(result)
    (folder / "summary.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
