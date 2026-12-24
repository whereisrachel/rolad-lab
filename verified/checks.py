"""Run against the 53-card runtime. Fail on any information leak or A/A drift."""

import argparse
import os
from pathlib import Path

import arena as a
import numpy as np
from search import Budget, State, evaluate


def twins(model, depth=16, strict=False):
    m = a.Match("o_elfnote", 0)
    rng = np.random.default_rng([911731, 3])
    seed = int(rng.integers(1, 2**31 - 1))
    rng.integers(0, 1)
    mine, other = [tuple(int(x) for x in rng.permutation(a.DECK[n])) for n in m.names]
    alt = tuple(int(x) for x in np.random.default_rng([32065, 3]).permutation(other))
    a.require(other[:5] != alt[:5], "missing hidden change")
    samples = []
    for own, opp, s in [(mine, other, seed), (mine, alt, seed), (mine[:5] + mine[5:][::-1], other, 17)]:
        _, o, tp = a.fresh(m, ((own, opp), s), "table")
        sig = a.view(o)
        a.require(
            tp == 0 and tuple(mine[:5]) == (98567237, 14558127, 26237713, 44001993, 89558743),
            "fixture changed",
        )
        if strict:
            a.require(
                sig == "af4cd102a208624eb682eed37d1cb3990845cb1092dea570b062ec5089fd2381",
                "wrong audited state",
            )
        res = evaluate(
            State(m, 0, mine[:5], (), sig),
            [model, model],
            Budget(worlds=3, width=3, attempts=32, depth=depth),
        )
        a.require(res["choice"] is not None, "no supported choice")
        res["selected"] = a.label(o, res["choice"])
        samples.append(res)
        print("opening", sig, res["selected"], res["accepted"], flush=True)
    a.require(samples[0] == samples[1] == samples[2], "hidden intervention changed decision or score")
    # A visible change must reach the search boundary.
    _, changed, _ = a.fresh(m, ((mine[::-1], other), seed), "table")
    a.require(a.view(changed) != sig, "ignored visible change")
    missing = evaluate(State(m, 0, mine[:5], (), a.view(changed)), [model, model], Budget(2, 2, 2, 1))
    a.require(missing["accepted"] == 0 and missing["choice"] is None, "unsafe fallback")
    return samples


def main():
    p = argparse.ArgumentParser()
    p.add_argument("model", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--depth", type=int, default=16)
    p.add_argument("--strict", action="store_true")
    args = p.parse_args()
    path = args.model.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    a.init(os.environ["ROLAD_RUN"])
    model = a.Policy(path)
    t = twins(model, args.depth, args.strict)
    evidence = {"model": model.id, "assets": a.ASSETS, "depth": args.depth, "twins": t, "games": []}
    for s in (0, 1):
        m = a.Match("o_elfnote", s)
        w = a.deal(m, "identity", 28, stress=bool(s))
        g = a.play(m, w, [model, model])
        h = a.play(m, w, [model, model])
        a.require(g == h, "A/A mismatch")
        evidence["games"].append(g)
        print("identical", s, g["moves"], g["replay"])
    a.require(a.core.engine_errors() == 0, "engine errors")
    (out / "passed.json").write_text(a.canonical(evidence))
    print("PASS", flush=True)


if __name__ == "__main__":
    main()
