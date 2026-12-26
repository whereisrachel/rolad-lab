"""Fixed synthetic deals. No model, private files, or network access in this process."""
import base64
import os
import sys
import time
import zlib

import numpy as np
from full_train import a, d, ParallelGames


def pack(g, reward):
    return b"".join([*(g.obs[k].tobytes() for k in a.K), g.tp.astype('u1').tobytes(),
                     g.reset.astype('u1').tobytes(), reward.astype('i1').tobytes()])


def seed(index):
    return 804011 + 11003 * index


def main(index):
    a.require(0 <= index < 16, "trial")
    a.init(os.environ["ROLAD_RUN"])
    g = ParallelGames(seed(index), 4)
    reward = np.zeros(40, dtype=np.int8)
    previous = None
    moves = 0
    for i in range(129):
        raw = np.frombuffer(pack(g, reward), np.uint8)
        delta = raw if previous is None else raw ^ previous
        previous = raw
        payload = base64.b64encode(zlib.compress(delta, 2)).decode("ascii")
        us = 0 if i == 0 else (time.monotonic_ns() - before) // 1000
        print("FRAME", i, moves, int(g.count[:, 1].sum()), us, payload, flush=True)
        if i == 128:
            return
        line = sys.stdin.buffer.readline(60).strip()
        actions = np.frombuffer(base64.b64decode(line, validate=True), np.uint8)
        before = time.monotonic_ns()
        banned = (g.obs["actions_"][:, :, 3] == 0) | d.forbidden(g.obs, g.focus, g.reset)
        banned[g.reset, 0] = False
        a.require(len(actions) == 40 and max(actions) < 128 and
                  not banned[np.arange(40), actions].any(), "illegal move")
        moves += int((~g.reset).sum())
        reward, end = g.step(actions.astype(np.int32))
        a.require(np.array_equal(end, g.reset) and a.core.engine_errors() == 0, "engine")


if __name__ == "__main__":
    main(int(sys.argv[1]))
