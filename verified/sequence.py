"""Experimental turn-two timing rule. Bounded, separate fixed-six and three-card drills."""

import argparse
import json
import os
import random
import time
from pathlib import Path

import arena as a
from intervention import SIX
from paired import contrast, load, verify


def apprentice_first(o, rank):
    # Use only the current player's action menu and hand. No deck order or history tape.
    act = rank[0]
    actions = o["actions_"][0]
    if (
        int(o["global_"][0, 4]) != 2
        or actions[act, 3] != 1
        or actions[act, 4] != 8
        or a.card(o, act) != 17473466
    ):
        return act
    if not any(
        c[2] == 2 and not c[4] and a.IDS.get(int(c[0]) * 256 + int(c[1])) == 24088928
        for c in o["cards_"][0]
    ):
        return act
    choices = [i for i in rank if actions[i, 4] == 3 and a.card(o, i) == 30603688]
    return choices[0] if len(choices) == 1 else act


def candidate(match, w, models):
    a.require(match == a.Match("o_toon", 1), "unvalidated matchup")
    log = []

    def choose(tp, o, rank, logits):
        if tp == 1 and not log and o["global_"][0, 4] == 2 and o["actions_"][0, rank[0], 3] == 1:
            act = apprentice_first(o, rank)
            log.append(dict(before=rank[0], after=act, view=a.view(o)))
            return act
        return rank[0]

    return a.play(match, w, models, choose), log


def scenario(m, split, mode, i):
    orders, seed = a.deal(m, split + "-" + mode, i)
    rng = random.Random(a.canonical([split, mode, i, "fixed cards"]))
    if mode == "six":
        own = a.shuffle(a.DECK[m.focus], rng, SIX)
    elif mode == "three":
        # Randomize all six slots, including which card arrives on the draw.
        draw = a.shuffle(a.DECK[m.focus], rng, SIX[-3:])
        own = tuple(rng.sample(draw[:6], 6)) + draw[6:]
    else:
        raise a.Invalid("bad stratum")
    return ((orders[0], own), seed)


def run(folder, plan, k):
    a.require(k in range(4), "bad worker")
    models = load(plan, Path(os.environ["ROLAD_CK"]))
    players = [models["wide"], models["incumbent"]]
    m = a.Match("o_toon", 1)
    start = time.monotonic()
    with (folder / f"part-{k}.jsonl").open("x") as log:
        for i in range(k, plan["n"], 4):
            for mode in ("six", "three"):
                a.require(time.monotonic() - start < 600, "budget exhausted")
                w = scenario(m, plan["split"], mode, i)
                base = a.play(m, w, players)
                test, entry = candidate(m, w, players)
                print(
                    a.canonical(
                        dict(i=i, mode=mode, arms=[base, test], entry=entry, plan=a.fingerprint(plan))
                    ),
                    file=log,
                    flush=True,
                )
                print(mode, i, round(time.monotonic() - start, 2), flush=True)


def audit(folder, plan):
    m = a.Match("o_toon", 1)
    rows = [
        json.loads(line)
        for k in range(4)
        for line in (folder / f"part-{k}.jsonl").read_text().splitlines()
    ]
    a.require(len(rows) == plan["n"] * 2, "incomplete")
    out = {}
    for mode in ("six", "three"):
        sample = sorted([r for r in rows if r["mode"] == mode], key=lambda r: r["i"])
        a.require([r["i"] for r in sample] == list(range(plan["n"])), "bad scenarios")
        changed = 0
        pairs = []
        for r in sample:
            a.require(r["plan"] == a.fingerprint(plan), "plan drift")
            w = scenario(m, plan["split"], mode, r["i"])
            left, right = r["arms"]
            for g in (left, right):
                verify(m, w, g)
            entry = r["entry"]
            a.require(len(entry) <= 1, "extra override")
            if entry and entry[0]["before"] != entry[0]["after"]:
                x, y = next(
                    (x, y) for x, y in zip(left["trace"], right["trace"], strict=False) if x[3] != y[3]
                )
                a.require(
                    x[:3] == y[:3] == [1, 2, entry[0]["view"]]
                    and x[3] == entry[0]["before"]
                    and y[3] == entry[0]["after"],
                    "branch drift",
                )
                changed += 1
            else:
                a.require(left == right, "A/A failure")
            pairs.append((left["win"], right["win"]))
        out[mode] = dict(**contrast(pairs), changed=changed)
    out.update(
        plan=a.fingerprint(plan),
        games=len(rows) * 2,
        moves=sum(g["moves"] for r in rows for g in r["arms"]),
        automatic_promotion=False,
    )
    with (folder / "result.json").open("x") as f:
        json.dump(out, f, indent=2)
    print(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--prepare", type=Path)
    p.add_argument("--split")
    p.add_argument("--shard", type=int)
    k = p.parse_args()
    folder = k.folder.resolve()
    code = {
        f: a.hashfile(Path(__file__).with_name(f))
        for f in ("arena.py", "pool.py", "paired.py", "intervention.py", "sequence.py", "search.py")
    }
    if k.prepare:
        old = json.loads((k.prepare / "plan.json").read_text())
        a.require(k.split and k.split != old["split"], "fresh split required")
        plan = dict(
            models={name: old["models"][name] for name in ("wide", "incumbent")},
            assets=old["assets"],
            code=code,
            split=k.split,
            n=40,
            primary="six",
            secondary="three",
        )
        folder.mkdir(exist_ok=False, parents=True)
        (folder / "plan.json").write_text(json.dumps(plan, indent=2))
        print(a.fingerprint(plan))
        return
    plan = json.loads((folder / "plan.json").read_text())
    a.init(os.environ["ROLAD_RUN"])
    a.require(plan["assets"] == a.ASSETS and plan["code"] == code, "runtime drift")
    if k.shard is None:
        audit(folder, plan)
    else:
        run(folder, plan, k.shard)


if __name__ == "__main__":
    main()
