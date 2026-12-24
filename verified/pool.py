"""Build a frozen local policy by averaging compatible checkpoints. No optimizer or hub."""

from pathlib import Path

import arena as a
import torch


def average(paths):
    a.require(len(paths) >= 2, "need multiple snapshots")
    ids = []
    for j, path in enumerate(paths):
        p = a.Policy(Path(path))
        a.require(p.id not in ids, "duplicate weights")
        ids.append(p.id)
        if not j:
            dst = p
            current = dst.model.state_dict()
            continue
        for key, w in p.model.state_dict().items():
            if w.is_floating_point():
                current[key].lerp_(w, 1 / (j + 1))
            else:
                a.require(torch.equal(current[key], w), "state buffer mismatch")
    a.require(all(torch.isfinite(x).all() for x in dst.model.parameters()), "invalid mixture")
    dst.id = a.fingerprint(["mean-v1", ids])
    return dst
