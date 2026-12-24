"""Bounded pregame opponent rehearsal and a visible-information committee.
Only the referee deals real worlds. Rehearsals never receive the real ROLAD hand.
"""

import argparse
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

import arena as a
import numpy as np
from paired import contrast, load, schedule, verify


class Committee:
    def __init__(self, pilots):
        a.require(len({p.id for p in pilots}) == len(pilots) == 3, "require three distinct policies")
        self.pilots = pilots
        self.id = a.fingerprint(["vote-v1", [p.id for p in pilots]])
        self.stats = Counter()

    def zero(self):
        self.stats.clear()
        return [p.zero() for p in self.pilots]

    def predict(self, o, mem, restrict=True):
        votes = [p.predict(o, h, restrict) for p, h in zip(self.pilots, mem, strict=True)]
        opts = votes[0][1]
        a.require(all(set(r) == set(opts) for _, r, _, _ in votes), "inconsistent menu")
        probs = []
        for _, rank, _, logits in votes:
            x = np.exp(logits[opts].astype(np.float64) - float(logits[rank[0]]))
            probs.append(x / x.sum())
        scores = np.full(len(votes[0][3]), -np.inf)
        totals = np.mean(probs, axis=0)
        counts = Counter(r[0] for _, r, _, _ in votes)
        for i, prob in zip(opts, totals, strict=True):
            scores[i] = prob + int(counts[i] >= 2)
        rank = sorted(opts, key=lambda x: -scores[x])
        if int(o["global_"][0, 4]) == 2 and len(opts) > 1:
            self.stats["turn_two"] += 1
            self.stats["disagree"] += int(len(counts) > 1)
            self.stats["override"] += int(rank[0] != opts[0])
        return [v[0] for v in votes], rank, float(np.mean([v[2] for v in votes])), scores


def rehearsal_world(m, hand):
    a.require(m.seat == 1 and len(hand) == 5, "only opponent first")
    rng = random.Random(a.canonical(["rehearsal-v1", m.names, hand]))
    return (
        (a.shuffle(a.DECK[m.foe], rng, hand), a.shuffle(a.DECK[m.focus], rng)),
        rng.randrange(1, 2**31),
    )


def rehearse(m, hand, options, reference):
    # The same hypothetical ROLAD draw and opposing unseen pile are used
    # for each candidate. Score from the simulated ROLAD player's perspective.
    imagined = rehearsal_world(m, hand)
    values = []
    for pilot in options:
        pilots = [pilot, reference]
        mem = [p.zero() for p in pilots]
        e, o, tp = a.fresh(m, imagined, "rehearsal")
        for n in range(1, 1001):
            mem[tp], rank, v, _ = pilots[tp].predict(o, mem[tp], tp == m.seat)
            if tp == m.seat and o["global_"][0, 4] >= 2 and o["actions_"][0, rank[0], 3] == 1:
                values.append(v)
                break
            o, tp, end = a.step(e, rank[0], tp, n)
            if end is not None:
                values.append(1.0 if end[0] == m.seat else -1.0)
                break
    a.require(len(values) == len(options) and np.isfinite(values).all(), "incomplete rehearsal")
    return int(np.argmin(values)), values


def recipe(folder):
    plan = json.loads((folder / "plan.json").read_text())
    a.require(1 <= plan["workers"] <= 6 and plan["assets"] == a.ASSETS, "asset drift")
    a.require(
        plan["code"]
        == {
            f: a.hashfile(Path(__file__).with_name(f))
            for f in ("arena.py", "pool.py", "paired.py", "search.py", "pressure.py")
        },
        "source changed",
    )
    a.require(plan["voters"] == [plan["base"], "late", "wide"], "bad voters")
    return plan


def options(ids):
    return [ids[0], ids[1], "recent" if ids[1] == "late" else "late"]


def run(folder, plan, shard):
    a.require(0 <= shard < plan["workers"], "bad worker")
    bank = load(plan, Path(os.environ["ROLAD_CK"]))
    base = bank[plan["base"]]
    committee = Committee([bank[name] for name in plan["voters"]])
    start = time.monotonic()
    with (folder / f"part-{shard}.jsonl").open("x") as out:
        for idx, (key, ids) in enumerate(schedule(plan)):
            if idx % plan["workers"] != shard:
                continue
            a.require(time.monotonic() - start < 600, "time limit")
            f, i = key
            m = a.Match(f, 1)
            w = a.deal(m, plan["split"], i)
            panel = [bank[n] for n in options(ids)]
            which, values = rehearse(m, tuple(w[0][0][:5]), panel, base)
            opp = panel[which]
            games = [
                a.play(m, w, [old, me]) for old, me in [(panel[0], base), (opp, base), (opp, committee)]
            ]
            print(
                a.canonical(
                    dict(
                        key=key,
                        plan=a.fingerprint(plan),
                        selection=which,
                        values=values,
                        panels=options(ids),
                        stats=dict(committee.stats),
                        games=games,
                    )
                ),
                file=out,
                flush=True,
            )
            print(idx, f, round(time.monotonic() - start, 2), flush=True)


def check(folder, plan):
    rows = [
        json.loads(line)
        for j in range(plan["workers"])
        for line in (folder / f"part-{j}.jsonl").read_text().splitlines()
    ]
    expected = list(schedule(plan))
    index = {tuple(r["key"]): r for r in rows}
    a.require(len(index) == len(expected) == len(rows), "missing or duplicate games")
    out = []
    stats = Counter()
    used = Counter()
    for key, ids in expected:
        f, i = key
        m = a.Match(f, 1)
        w = a.deal(m, plan["split"], i)
        r = index[key]
        a.require(r["plan"] == a.fingerprint(plan) and r["panels"] == options(ids), "route drift")
        vals = r["values"]
        a.require(
            len(vals) == 3 and np.isfinite(vals).all() and r["selection"] == int(np.argmin(vals)),
            "bad selection",
        )
        used[r["panels"][r["selection"]]] += 1
        games = r["games"]
        a.require(len(games) == 3, "bad arms")
        for g in games:
            verify(m, w, g)
        if r["selection"] == 0:
            a.require(games[0] == games[1], "A/A failure")
        stats.update(r["stats"])
        stats["boards"] += int(r["stats"].get("turn_two", 0) > 0)
        stats["changed_boards"] += int(r["stats"].get("override", 0) > 0)
        out.append([f] + [g["win"] for g in games])

    def group(foe):
        subset = [r for r in out if not foe or r[0] == foe]
        return dict(
            opponent=contrast([(1 - x, 1 - y) for _, x, y, _ in subset]),
            pilot=contrast([(y, z) for _, _, y, z in subset]),
        )

    a.require(a.core.engine_errors() == 0, "engine errors")
    result = dict(
        overall=group(None),
        by_deck={f: group(f) for f in a.OPPS},
        committee=dict(stats),
        selection=dict(used),
        plan=a.fingerprint(plan),
        split=plan["split"],
        games=3 * len(out),
        moves=sum(g["moves"] for r in rows for g in r["games"]),
        automatic_promotion=False,
    )
    with (folder / "result.json").open("x") as report:
        json.dump(result, report, indent=2)
    print(result["overall"], result["committee"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--shard", type=int)
    p.add_argument("--prepare", type=Path)
    p.add_argument("--split")
    k = p.parse_args()
    folder = k.folder.resolve()
    if k.prepare:
        old = json.loads((k.prepare / "plan.json").read_text())
        a.require(k.split and k.split != old["split"], "require fresh split")
        old.pop("budget")
        old["code"]["pressure.py"] = a.hashfile(__file__)
        old.update(
            n=12,
            workers=4,
            split=k.split,
            voters=[old["base"], "late", "wide"],
            primary="committee against rehearsal opponent, going second",
        )
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "plan.json").write_text(json.dumps(old, indent=2))
        print(a.fingerprint(old))
        return
    a.init(os.environ["ROLAD_RUN"])
    plan = recipe(folder)
    if k.shard is None:
        check(folder, plan)
    else:
        run(folder, plan, k.shard)


if __name__ == "__main__":
    main()
