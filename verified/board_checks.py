"""Revisit saved second-seat search failures. The trace is for the referee only."""

import argparse
import json
import os
from pathlib import Path

import arena as a
from search import Budget, State, evaluate, propose


def reconstruct(m, w, models, trace=None):
    # Reconstruct a public decision from the recorded game or from an
    # independently proposed game. Do not pass the tape into the planner.
    e, o, tp = a.fresh(m, w, "fixture")
    h = []
    mem = [p.zero() for p in models]
    for n in range(1, 1001):
        opts = a.legal(o, tp == m.seat)
        if tp == m.seat and len(opts) > 1:
            return State.observe(m, tp, w[0][tp][:5], h, o)
        if trace is not None:
            side, turn, sig, act, _ = trace[n - 1]
            a.require(
                side == tp and int(o["global_"][0, 4]) == turn and a.view(o) == sig and act in opts,
                "fixture drift",
            )
        else:
            mem[tp], rank, _, _ = models[tp].predict(o, mem[tp], tp == m.seat)
            act = rank[0]
        if tp == m.seat:
            h.append((a.view(o), act))
        o, tp, end = a.step(e, act, tp, n)
        if end is not None:
            return None
    raise a.Invalid("root not reached")


def check(source, models, output, limit, depth):
    training = json.loads((source / "training.json").read_text())["version"]
    a.require(
        training["assets"] == a.ASSETS
        and training["model"] == models[1].id
        and training["panel"] == [models[0].id],
        "wrong comparison",
    )
    prior = training["search"]
    budget = Budget(**dict(prior, attempts=limit, depth=depth))
    results = []
    checked = False
    rows = [json.loads(line) for line in (source / "rollouts.jsonl").read_text().splitlines()]
    a.require([x["i"] for x in rows] == list(range(len(rows))), "missing games")
    output.mkdir(exist_ok=False, parents=True)
    with (output / "roots.jsonl").open("x") as log:
        for r in rows:
            if r["seat"] != 1:
                continue
            m = a.Match(r["foe"], 1)
            w = a.deal(m, "learner-" + str(training["seed"]), r["i"])
            game = r["game"]
            a.require(
                game["deal"] == a.fingerprint(w) and game["replay"] == a.fingerprint(game["trace"]),
                "wrong saved trace",
            )
            state = reconstruct(m, w, models, game["trace"])
            a.require(state and state.current == r["teaching"]["view"], "wrong board")
            res = evaluate(state, models, budget)
            twin = False
            if res["choice"] is not None and not checked:
                for j, alt in enumerate(propose(state, budget), 1):
                    if j > res["attempts"]:
                        break
                    if sorted(alt[0][0][:5]) == sorted(w[0][0][:5]) or alt[1] == w[1]:
                        continue
                    observed = reconstruct(m, alt, models)
                    if observed == state:
                        a.require(
                            evaluate(observed, models, budget) == res, "hidden twin reversed scores"
                        )
                        checked = twin = True
                        break
            comparison = []
            if res["choice"] is not None:
                baseline = a.play(m, w, models)

                def apply_once(tp, o, rank, logits, root=state, move=res["choice"]):
                    if tp == root.side and a.view(o) == root.current:
                        return move
                    return rank[0]

                challenger = a.play(m, w, models, choose=apply_once)
                for game in [baseline, challenger]:
                    step = next(x for x in game["trace"] if x[0] == m.seat and x[2] == state.current)
                    comparison.append(dict(move=step[4], win=game["win"], replay=game["replay"]))
            row = dict(
                foe=m.foe, before=r["teaching"]["accepted"], after=res, twin=twin, paired=comparison
            )
            print(a.canonical(row), file=log, flush=True)
            print(m.foe, res["accepted"], res["attempts"], res["terminal"], twin, flush=True)
            results.append(row)
    a.require(checked and a.core.engine_errors() == 0, "no verified hidden twin or engine error")
    report = dict(
        assets=a.ASSETS,
        budget=vars(budget),
        prior=prior,
        model=[p.id for p in models],
        tested=len(results),
        supported=sum(r["after"]["choice"] is not None for r in results),
        twins=sum(r["twin"] for r in results),
    )
    (output / "passed.json").write_text(a.canonical(report))


def main():
    p = argparse.ArgumentParser()
    for name in ("source", "opponent", "pilot", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--attempts", type=int, default=12)
    p.add_argument("--depth", type=int, default=0)
    args = p.parse_args()
    paths = [x.resolve() for x in (args.source, args.opponent, args.pilot, args.output)]
    a.require(2 <= args.attempts <= 64 and 0 <= args.depth <= 128, "bad budget")
    a.init(os.environ["ROLAD_RUN"])
    check(paths[0], [a.Policy(x) for x in paths[1:3]], paths[3], args.attempts, args.depth)


if __name__ == "__main__":
    main()
