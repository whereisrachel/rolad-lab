"""Regression cases with the pinned public CPU fixture. No training or exports."""
import os
import sys
from pathlib import Path
import arena as a
from elf_lines import Line, PLANS, TRAPS, verify_pair


def test(mode):
    a.require(mode in PLANS, "invalid regression case")
    a.init(os.environ["ROLAD_RUN"])
    match = a.Match("o_elfnote", 1)
    fixture = Path(os.environ["RESEARCH_FIXTURE"])
    a.require(a.hashfile(fixture) == "fae03ce16f1d9951d5f44108be286a8c7a0400547fbc6eb56d03911c2b09c756",
              "fixture drift")
    pilot = a.Policy(fixture)
    checked = changed = 0
    for i in range(200):
        world = a.deal(match, "elf-ci-v1", i)
        if bool(TRAPS.intersection(world[0][1][:5])) != (mode in PLANS[:4]):
            continue
        line = Line(mode)
        def choose(tp, obs, rank, logits):
            return line.choose(obs,rank) if tp == 1 else rank[0]
        games = [a.play(match,world,(pilot,pilot),select) for select in (None,choose)]
        pivot = verify_pair(*games,line)
        for game in games:
            env, obs, tp = a.fresh(match,world,"ci-replay")
            for n,(side,turn,view,act,label) in enumerate(game["trace"],1):
                a.require(tp == side and a.view(obs) == view and act in a.legal(obs,tp==1)
                          and a.label(obs,act) == label, "invalid trace")
                obs,tp,end = a.step(env,act,tp,n)
                a.require((end is not None) == (n == game["moves"]), "end drift")
            a.require(int(end[0] == 1) == game["win"] and end[1] == game["reason"], "result drift")
        checked += 1
        changed += int(pivot is not None)
        if checked == 5:
            break
    a.require(a.core.engine_errors() == 0 and checked == 5, "incomplete suite")
    print(mode, "verified pairs",checked,"changed lines",changed,flush=True)


if __name__ == "__main__":
    test(sys.argv[1])
