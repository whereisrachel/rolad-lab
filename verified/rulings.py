"""Deterministic ROLAD ruling fixtures. Exercise actual card scripts on the frozen lists."""

import os
import random

import arena as a

NERVEDO = 17473466
VIDOLIUM = 70488851
FINMEL = 34541940
ASH = 14558127


def exercise(use_negate):
    match = a.Match("o_elfnote", 0)
    rng = random.Random(333)
    hands = [(NERVEDO, VIDOLIUM, FINMEL, 97556336, 98567237), (ASH,)]
    orders = [a.shuffle(a.DECK[d], rng, hand=h) for d, h in zip(match.names, hands, strict=True)]
    env, obs, tp = a.fresh(match, (orders, 713), "ruling")
    trace = []

    def choose(player, msg, code=None, verb=None):
        nonlocal obs, tp
        a.require(
            tp == player and int(obs["actions_"][0, 0, 3]) == msg, "unexpected priority or prompt"
        )
        eligible = [
            j
            for j in a.legal(obs, player == 0)
            if (code is None or a.card(obs, j) == code)
            and (verb is None or int(obs["actions_"][0, j, 4]) == verb)
        ]
        a.require(eligible, "missing legal response")
        act = eligible[0]
        trace.append(a.label(obs, act))
        obs, tp, done = a.step(env, act, tp, len(trace))
        a.require(done is None, "unexpected termination")

    choose(0, 1, NERVEDO, 8)
    choose(0, 11)
    choose(0, 1, FINMEL, 8)
    choose(1, 2, ASH, 8)
    if use_negate:
        choose(0, 7, NERVEDO, 8)
        choose(0, 11)
        choose(0, 5, FINMEL)
        a.require(
            tp == 0 and list(obs["global_"][0, [10, 11, 14]]) == [1, 0, 16],
            "Finmel did not resolve or Nervedo did not leave the scale",
        )
        choose(0, 7, FINMEL, 8)
        a.require(tp == 0 and int(obs["global_"][0, 8]) == 47, "draw did not resolve")
    else:
        choose(0, 7, verb=9)
        a.require(
            tp == 0 and list(obs["global_"][0, [8, 10, 11, 14]]) == [48, 0, 1, 15],
            "declining the negate did not preserve the scale and stop Finmel",
        )
    return trace


if __name__ == "__main__":
    a.init(os.environ["ROLAD_RUN"])
    print("Negate", exercise(True))
    print("Decline", exercise(False))
    print("PASS")
