"""CPU integration test using a disposable public fixture. No upload or promotion."""
import copy
import os
from pathlib import Path
import sys

import torch

import full_train as train
from full_train import a, d


def main():
    checkpoint = Path(sys.argv[1]).resolve()
    foe = sys.argv[2]
    a.require(foe in a.OPPS, "unknown opponent")
    seed = 451251 + 773 * a.OPPS.index(foe)
    a.init(os.environ["ROLAD_RUN"])
    d.DEVICE = "cpu"
    a.OPPS = (foe,)
    # Exercise both groups, both seats and all lane roles in a short unroll.
    train.T = 8
    torch.manual_seed(seed)
    fixed = a.Policy(checkpoint).model.requires_grad_(False)
    net = copy.deepcopy(fixed).train().requires_grad_(True)
    actor = copy.deepcopy(fixed)
    opt = torch.optim.Adam(net.parameters(), lr=.00003, eps=1e-5)
    left = train.Trainer(actor, opt, fixed, seed, 0)
    right = train.Trainer(actor, None, fixed, seed + 10001, 1)
    # Production allocates ten match counters. This shard runs a single opponent.
    for group in (left, right):
        group.g.count = group.g.count[:len(group.g.envs)]
    order = [torch.randperm(x.size) for x in (left, right)]
    first = left.collect()
    left.net = net
    stats = left.minibatches(*first[:2], order[0], 4)
    second = right.collect()
    stats += left.minibatches(*second[:2], order[1], 4)
    losses = left.finish_update(stats, first[2] + second[2])
    train.validate(dict(model=net.state_dict(), optim=opt.state_dict(), lr=opt.param_groups[0]["lr"]))
    changed = set()
    for k, v in fixed.state_dict().items():
        a.require(torch.equal(actor.state_dict()[k], v), "snapshot drift")
        if not torch.equal(net.state_dict()[k], v):
            changed.add(k.split(".")[0])
    a.require(changed == set(train.GROUPS) and a.core.engine_errors() == 0, "failed CPU update")
    print(foe, "both seats", left.moves + right.moves, "moves", sorted(changed), losses)


if __name__ == "__main__":
    main()
