"""A targeted sequencing experiment. Never mix these fixed-hand games with natural trials."""

import argparse
import json
import os
import random
from pathlib import Path

import arena as a
from paired import contrast, load, verify

SIX = (60764609, 36270527, 24461358, 17473466, 24088928, 30603688)


def run_arm(match, w, models, move):
    entry = []

    def choose(tp, o, rank, logits):
        if tp != 1 or entry or o["global_"][0, 4] != 2 or o["actions_"][0, rank[0], 3] != 1:
            return rank[0]
        hits = [
            [i for i in rank if a.card(o, i) == code and o["actions_"][0, i, 4] == verb]
            for code, verb in [(17473466, 8), (30603688, 3)]
        ]
        eligible = all(len(x) == 1 for x in hits)
        pick = hits[move][0] if eligible else rank[0]
        entry.append(dict(view=a.view(o), baseline=rank[0], eligible=eligible, pick=pick))
        return pick

    g = a.play(match, w, models, choose)
    verify(match, w, g)
    return g, entry


def main():
    p = argparse.ArgumentParser()
    p.add_argument("lineup", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--same-board", action="store_true")
    k = p.parse_args()
    plan = json.loads((k.lineup / "plan.json").read_text())
    folder = k.folder.resolve()
    a.init(os.environ["ROLAD_RUN"])
    a.require(a.ASSETS == plan["assets"], "runtime change")
    bank = load(plan, Path(os.environ["ROLAD_CK"]))
    models = [bank["wide"], bank["incumbent"]]
    m = a.Match("o_toon", 1)
    namespace = "fixed-six-v1"
    n = 8 if k.same_board else 20
    folder.mkdir(parents=True, exist_ok=False)
    spec = dict(
        n=n,
        same_board=k.same_board,
        namespace=namespace,
        models=[p.id for p in models],
        assets=a.ASSETS,
        six=SIX,
        code=a.hashfile(__file__),
    )
    (folder / "plan.json").write_text(a.canonical(spec))
    paired = []
    used = set()
    start = set()
    eligible = 0
    default = 0
    with (folder / "games.jsonl").open("x") as log:
        for i in range(n):
            orders, seed = a.deal(m, "pilot-dev2", 15) if k.same_board else a.deal(m, namespace, i)
            own = a.shuffle(
                a.DECK[m.focus], random.Random(a.canonical([namespace, k.same_board, i])), SIX
            )
            w = ((orders[0], own), seed)
            arms = [run_arm(m, w, models, j) for j in (0, 1)]
            (g, left), (h, right) = arms
            a.require(g["deal"] not in used and bool(left) == bool(right), "duplicate or drift")
            used.add(g["deal"])
            if left:
                u, v = left[0], right[0]
                a.require(u["view"] == v["view"] and u["eligible"] == v["eligible"], "prefix drift")
                start.add(u["view"])
                eligible += int(u["eligible"])
                default += int(u["eligible"] and u["baseline"] == u["pick"])
            if not left or not left[0]["eligible"]:
                a.require(g == h, "non-intervention drift")
            paired.append((g["win"], h["win"]))
            print(a.canonical(dict(i=i, arms=arms)), file=log, flush=True)
            print(i, flush=True)
    a.require(not k.same_board or len(start) == 1, "board change")
    result = dict(
        outcomes=contrast(paired),
        eligible=eligible,
        default_nervedo=default,
        views=list(sorted(start)),
        moves=sum(
            g[0]["moves"]
            for row in (json.loads(line) for line in (folder / "games.jsonl").read_text().splitlines())
            for g in row["arms"]
        ),
    )
    (folder / "result.json").write_text(json.dumps(result, indent=2))
    print(result["outcomes"], eligible, default)


if __name__ == "__main__":
    main()
