"""Locked within-deal ablation of the three partner slots in the Toon drill."""

import argparse
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import arena as a
from paired import contrast, load, verify
from sequence import SIX, candidate

MODES = ("intact", "replace_engraver", "replace_ars", "replace_records", "replace_all")
SPLIT = "toon-partners-v1-39084"
N = 24


def scenarios(match, i):
    orders, seed = a.deal(match, SPLIT, i)
    rng = random.Random(a.canonical([SPLIT, i, "replacement"]))
    # Sample from outside the six identities so a swap always changes the hand.
    available = [x for x in a.DECK[match.focus] if x not in SIX]
    extras = rng.sample(available, 3)
    pool = list(a.DECK[match.focus])
    for code in SIX + tuple(extras):
        pool.remove(code)
    rng.shuffle(pool)
    positions = rng.sample(range(6, len(a.DECK[match.focus])), 3)
    order = list(SIX) + pool
    for pos, extra in sorted(zip(positions, extras, strict=True)):
        order.insert(pos, extra)
    for j, mode in enumerate(MODES):
        deck = list(order)
        for k in range(3):
            if j == 4 or j == k + 1:
                deck[k], deck[positions[k]] = deck[positions[k]], deck[k]
        yield mode, ((orders[0], tuple(deck)), seed)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("lineup", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--shard", type=int, choices=range(4))
    k = p.parse_args()
    folder = k.out.resolve()
    plan = json.loads((k.lineup / "plan.json").read_text())
    a.init(os.environ["ROLAD_RUN"])
    a.require(a.ASSETS == plan["assets"], "asset mismatch")
    spec = dict(
        n=N,
        split=SPLIT,
        models=plan["models"],
        assets=a.ASSETS,
        code={
            f: a.hashfile(Path(__file__).with_name(f))
            for f in (
                "transfer.py",
                "sequence.py",
                "intervention.py",
                "paired.py",
                "arena.py",
                "pool.py",
                "search.py",
            )
        },
    )
    m = a.Match("o_toon", 1)
    if k.shard is not None:
        folder.mkdir(exist_ok=True, parents=True)
        bank = load(plan, Path(os.environ["ROLAD_CK"]))
        models = [bank["wide"], bank["incumbent"]]
        start = time.monotonic()
        with (folder / f"part-{k.shard}.jsonl").open("x") as out:
            for i in range(k.shard, N, 4):
                for mode, w in scenarios(m, i):
                    a.require(time.monotonic() - start < 600, "timeout")
                    g = a.play(m, w, models)
                    h, entry = candidate(m, w, models)
                    print(
                        a.canonical(
                            dict(
                                index=i, mode=mode, plan=a.fingerprint(spec), games=[g, h], entry=entry
                            )
                        ),
                        file=out,
                        flush=True,
                    )
                print(i, round(time.monotonic() - start), flush=True)
        return
    data = [
        json.loads(line)
        for j in range(4)
        for line in (folder / f"part-{j}.jsonl").read_text().splitlines()
    ]
    index = {(r["index"], r["mode"]): r for r in data}
    a.require(len(data) == len(index) == N * len(MODES), "missing or duplicate")
    pairs = {s: [] for s in MODES}
    counts = Counter()
    boards = Counter()
    for i in range(N):
        for mode, w in scenarios(m, i):
            r = index[i, mode]
            a.require(r["plan"] == a.fingerprint(spec), "plan drift")
            left, right = r["games"]
            for g in [left, right]:
                verify(m, w, g)
            entry = r["entry"]
            if entry and entry[0]["before"] != entry[0]["after"]:
                x, y = next(
                    (x, y) for x, y in zip(left["trace"], right["trace"], strict=False) if x[3] != y[3]
                )
                a.require(
                    x[:3] == y[:3] == [1, 2, entry[0]["view"]]
                    and x[3] == entry[0]["before"]
                    and y[3] == entry[0]["after"],
                    "intervention mismatch",
                )
                counts[mode] += 1
            else:
                a.require(left == right, "unexpected divergence")
            pairs[mode].append((left["win"], right["win"]))
            boards[mode] += int(right["trace"][-1][1] <= 3 and not right["win"])
    result = dict(
        spec=spec,
        games=2 * len(data),
        moves=sum(g["moves"] for r in data for g in r["games"]),
        results={
            s: dict(**contrast(v), changed=counts[s], lost_by_turn_three=boards[s])
            for s, v in pairs.items()
        },
    )
    with (folder / "result.json").open("x") as f:
        json.dump(result, f, indent=2)
    print(result["results"])


if __name__ == "__main__":
    main()
