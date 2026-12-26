"""On-policy overlap with one immutable actor snapshot per 320-lane update."""
from concurrent.futures import ThreadPoolExecutor
import time

import torch

from duel_gpu import a
from rollout_graph import Inference


class Pipeline:
    def __init__(self, trainer, net, actor, fixed, opt, seed, mode):
        a.require(mode in ("paired", "overlap", "graph", "paired_graph", "overlap_graph"), "bad pipeline")
        self.mode = mode
        self.net, self.actor = net, actor
        self.play_stream = torch.cuda.Stream()
        self.learn_stream = torch.cuda.Stream()
        self.pool = ThreadPoolExecutor(1) if mode.startswith("overlap") else None
        self.graph = Inference(actor, fixed) if "graph" in mode else None
        self.left = trainer(net, opt, fixed, seed, None if mode == "graph" else 0)
        self.right = None if mode == "graph" else trainer(actor, None, fixed, seed+10001, 1)
        self.left.infer = self.graph
        if self.right:
            self.right.infer = self.graph
        torch.cuda.synchronize()

    def learn_part(self, batch, order, lanes):
        with torch.cuda.stream(self.learn_stream):
            stats = self.left.minibatches(batch[0], batch[1], order, lanes)
            self.learn_stream.synchronize()
        return stats, time.monotonic()

    def run(self, lanes):
        began = time.monotonic()
        with torch.cuda.stream(self.play_stream):
            if self.right:
                # Copy in place. Captured kernels keep their original weight addresses.
                self.actor.load_state_dict(self.net.state_dict(), strict=True)
                self.left.net = self.actor
                order = [torch.randperm(x.size, device="cuda") for x in (self.left, self.right)]
            if self.graph:
                self.graph.capturing = True
            batch = self.left.collect()
            self.play_stream.synchronize()
            self.left.net = self.net
            first_done = time.monotonic()
            overlap = 0.
            if self.right is None:
                loss = self.left.update(*batch, lanes)
                collected = first_done
            else:
                if self.graph:
                    self.graph.capturing = False
                job = self.pool.submit(self.learn_part, batch, order[0], lanes) if self.pool else None
                # No learning on the second group until its entire trajectory is validated.
                # Any failure aborts the stage before a checkpoint can be published.
                try:
                    second = self.right.collect()
                    self.play_stream.synchronize()
                    collected = time.monotonic()
                finally:
                    if job is not None:
                        stats, finished = job.result()
                if job is None:
                    stats, finished = self.learn_part(batch, order[0], lanes)
                else:
                    overlap = min(finished, collected) - first_done
                # Allocator pools are stream-local. Running both sets of gradient
                # steps here lets the second group reuse the first group's buffers.
                with torch.cuda.stream(self.learn_stream):
                    stats += self.left.minibatches(second[0], second[1], order[1], lanes)
                    loss = self.left.finish_update(stats, batch[2] + second[2])
                    self.learn_stream.synchronize()
            self.play_stream.synchronize()
        elapsed = time.monotonic()-began
        timings = dict(rollout_seconds=round(collected-began,3),
                       learn_seconds=round(elapsed-(collected-began)+overlap,3),
                       concurrent_seconds=round(overlap,3),
                       graph_widths=sorted(self.graph.cache) if self.graph else [])
        return loss, timings

    def close(self):
        if self.pool:
            self.pool.shutdown(wait=True)
