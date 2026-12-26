"""Recurrent PPO from the archived full Adam checkpoint, using only live legal play."""
import copy
import json
import os
from pathlib import Path
import sys
import time

import numpy as np
import torch
from torch.nn import functional as F

import duel_gpu as d
from duel_gpu import a, tensor, write
from league_fast import ParallelGames, accelerate
from second_train import own_returns

ORIGINAL = "gpu_1798085982_2634.3M.pt"
STEPS = 2634336256
T = 64
TEMP = .82
GROUPS = ("encoder", "lstm", "actor", "critic")


def read(path):
    return json.loads(path.read_text())


def validate(state):
    model, optim = state["model"], state["optim"]
    values = list(model.values())
    ids = optim["param_groups"][0]["params"]
    a.require(len(optim["param_groups"]) == 1 and len(ids) == len(values) == len(optim["state"]),
              "incomplete Adam state")
    for param, key in zip(values, ids, strict=True):
        row = optim["state"][key]
        a.require(row["exp_avg"].shape == row["exp_avg_sq"].shape == param.shape
                  and row["step"].item() > 0, "Adam mismatch")
        a.require(all(torch.isfinite(x).all() for x in (param, *row.values()))
                  and (row["exp_avg_sq"] >= 0).all(), "invalid weight or optimizer")
    a.require(0 < state["lr"] == optim["param_groups"][0]["lr"] <= .0004, "invalid learning rate")


def load_source(spec):
    path = Path(spec["source"])
    origin = read(d.ROOT/"private/audit/checkpoint.json")[ORIGINAL]
    a.require(a.hashfile(path) == spec["sha256"] and origin[0] == STEPS, "source changed")
    state = torch.load(path, map_location="cpu", weights_only=True)
    if spec["sha256"] == origin[1]:
        a.require(state["global_step"] == STEPS, "wrong initial step")
    else:
        parent = read(path.parent/"plan.json")
        a.require(state["plan"] == a.fingerprint(parent) and state["origin"] == origin[1]
                  and parent["assets"] == a.ASSETS and state["global_step"] > STEPS,
                  "wrong training lineage")
    validate(state)
    return state, origin[1]


def save(folder, net, opt, plan, progress):
    n = progress["update"]
    filename = "model.pt" if progress["complete"] else f"resume-{n:04}.pt"
    tmp = folder/"weights.part"
    state = dict(model=net.state_dict(), optim=opt.state_dict(), global_step=progress["global_step"],
                 lr=opt.param_groups[0]["lr"], plan=a.fingerprint(plan), origin=plan["origin"])
    torch.save(state, tmp)
    disk = torch.load(tmp, map_location="cpu", weights_only=True)
    validate(disk)
    digest = a.hashfile(tmp)
    previous = folder/"checkpoint.json"
    old = read(previous)["file"] if previous.exists() else None
    tmp.replace(folder/filename)
    write(previous, dict(file=filename, sha256=digest, complete=progress["complete"],
                         update=n, progress=progress))
    if old and old.startswith("resume-") and Path(old).name == old and old != filename:
        (folder/old).unlink(missing_ok=True)


def log_policy(logits, banned):
    return F.log_softmax((logits / TEMP).masked_fill(banned[:, :logits.size(1)], -1e9), 1)


def rollout_masks(first, reset, ours, tactical, banned):
    # Transfer all engine masks together, before either model begins inference.
    flags = np.column_stack((first, reset, ours, tactical, banned))
    batch = tensor(flags)
    return (*batch[:, :4].unbind(1), batch[:, 4:])


class Trainer:
    def __init__(self, net, opt, fixed, seed, cohort=None):
        self.net, self.opt, self.fixed = net, opt, fixed
        width = d.BATCH if cohort is None else d.BATCH//2
        self.g = g = ParallelGames(seed, width)
        self.size = len(g.seats)
        lane = np.arange(self.size) % width
        if cohort is not None:
            lane = 2*lane + ((lane//8 + cohort) % 2)
        hard = (np.arange(self.size) // width < 4) & (g.seats == 1)
        self.infer = None
        self.learner = lane < np.where(hard, 28, 22)
        self.frozen = tensor((lane % 4) == 0)
        self.mem, self.ref = [[net.init_rnn_state(self.size, d.DEVICE) for _ in (0, 1)]
                              for _ in (0, 1)]
        self.moves = 0
        self.decisions = np.zeros(2, int)
        self.pending = [[] for _ in g.seats]
        self.ordinal = np.zeros((self.size, 5), int)
        self.credits = self.carried = self.window = 0

    @torch.no_grad()
    def collect(self):
        g = self.g
        start = self.mem
        history, records, ready = [], [], []
        self.window += 1
        for _ in range(T):
            reset, focus = g.reset, g.focus
            blocked = d.forbidden(g.obs, focus, reset)
            menu = g.obs["actions_"][:, :, 3]
            banned = (menu == 0) | blocked
            banned[reset, 0] = False
            ours = focus == self.learner
            tactical = ours & ~reset & ~np.isin(menu[:, 0], [11, 13]) & ((~banned).sum(1) > 1)
            self.decisions += [(tactical & focus).sum(), (tactical & ~focus).sum()]
            obs = {k: tensor(g.obs[k]) for k in a.K}
            first, done, learner, train_mask, block = rollout_masks(
                g.tp == 0, reset, ours, tactical, banned)
            prior = self.net.select(first, *self.mem)
            if self.infer is None:
                self.mem, logits, v, valid = self.net.step(obs, *self.mem, first, done)
                self.ref, ref, _, ok = self.fixed.step(obs, *self.ref, first, done)
            else:
                self.mem, logits, v, valid, self.ref, ref, ok = self.infer(
                    obs, self.mem, self.ref, first, done, int((menu != 0).sum(1).max()))
            policy = log_policy(logits, block)
            anchor = log_policy(ref, block)
            scores = torch.where((~learner & self.frozen)[:, None], anchor, policy)
            noise = -torch.empty_like(scores).exponential_().log()
            acts = (scores + noise * train_mask[:, None]).argmax(1)
            lp = policy.gather(1, acts[:, None]).flatten()
            cpu = torch.stack((acts.float(), v.flatten(), lp, valid.float(), ok.float()), 1).cpu().numpy()
            moves = cpu[:, 0].astype(np.int32)
            a.require(np.isfinite(cpu).all() and np.array_equal(cpu[:, 3] == 0, reset)
                      and np.array_equal(cpu[:, 4] == 0, reset) and not banned[np.arange(self.size), moves].any(),
                      "invalid rollout")
            # g.obs contains private concatenated arrays. Run the engine while the
            # GPU stores selected positions, then validate results before updating.
            g.send_moves(moves)
            records.append((*obs.values(), first, done, block, acts, lp, v.flatten(), train_mask,
                            F.pad(anchor.exp(), (0, 128-anchor.size(1)))))
            turn = g.obs["global_"][:, 4]
            idx = np.flatnonzero(tactical & focus & (g.seats == 1) & (turn >= 1) & (turn <= 4))
            order = self.ordinal[idx, turn[idx]]
            self.ordinal[idx, turn[idx]] += 1
            rows = idx[(order == 0) | ((turn[idx] == 2) & np.isin(order, [3, 11]))
                       | ((turn[idx] == 1) & (order == 2))]
            if len(rows):
                sel = tensor(rows)
                parts = [x.index_select(0, sel).unbind() for x in (*obs.values(), *prior, block, acts, lp, v.flatten())]
                for lane, sample in zip(rows, zip(*parts, strict=True), strict=True):
                    self.pending[lane].append((self.window, sample))
            reward, end = g.receive_moves()
            for lane in np.flatnonzero(end):
                result = float(reward[lane] if focus[lane] else -reward[lane])
                for window, sample in self.pending[lane]:
                    ready.append((sample, result))
                    self.credits += 1
                    self.carried += int(window != self.window)
                self.pending[lane].clear()
                self.ordinal[lane].fill(0)
            history.append((cpu[:, 1], focus, reward, end, reset))
            self.moves += int((~reset).sum())
        _, h, _, _, _ = d.encode(self.net, g.obs, self.mem, g.tp, g.reset)
        tail = self.net.critic(h).flatten().cpu().numpy() * np.where(g.focus, 1., -1.)
        advantages = own_returns(*(np.stack(x) for x in zip(*history)), tail)
        return start, [torch.stack(x) for x in zip(*records)] + [tensor(advantages)], ready

    def apply(self, loss):
        self.opt.zero_grad(set_to_none=True)
        loss.backward()
        a.require(all(p.grad is not None for p in self.net.parameters()), "disconnected parameter")
        torch.nn.utils.clip_grad_norm_(self.net.parameters(), .7, error_if_nonfinite=True)
        self.opt.step()

    def delayed(self, ready):
        if not ready:
            return
        samples, outcomes = zip(*ready)
        batch = [torch.stack(x) for x in zip(*samples)]
        obs = dict(zip(a.K, batch[:4]))
        c, h, block, act, old, v = batch[4:]
        fa, fs, mask, valid = self.net.encoder(obs)
        a.require(bool(valid.all()), "invalid delayed input")
        _, hidden = self.net.lstm((c, h), fs)
        logp = log_policy(self.net.actor(hidden, fa, mask), block)
        target = tensor(np.asarray(outcomes, np.float32))
        ratio = (logp.gather(1, act[:, None]).flatten() - old).clamp(-6, 6).exp()
        adv = (target - v).clamp(-2, 2)
        gain = torch.minimum(adv * ratio, adv * ratio.clamp(.85, 1.15))
        value = (self.net.critic(hidden).flatten() - target).square()
        self.apply(.25 * (-gain + .25 * value).mean())

    def update(self, start, data, ready, lanes):
        stats = self.minibatches(start, data, torch.randperm(self.size, device=d.DEVICE), lanes)
        return self.finish_update(stats, ready)

    def minibatches(self, start, data, order, lanes):
        stats = []
        for b in order.split(lanes):
            batch = [x.index_select(1, b).flatten(0, 1) for x in data]
            obs = dict(zip(a.K, batch[:4]))
            first, done, block, act, old, v, choice, anchor, adv = batch[4:]
            init = [tuple(x[b] for x in side) for side in start]
            _, logits, values, valid = self.net.unroll(obs, *init, done, first)
            a.require(torch.equal(valid, ~done), "reset drift")
            logp = log_policy(logits, block)
            diff = logp.gather(1, act[:, None]).flatten() - old
            ratio = diff.clamp(-10, 10).exp()
            gain = torch.minimum(adv * ratio, adv * ratio.clamp(.82, 1.18))
            prior = anchor[:, :logits.size(1)]
            kl = (prior * (prior.clamp_min(1e-30).log() - logp)).sum(1)
            entropy = -(logp.exp() * logp).sum(1)
            denom = choice.sum().clamp_min(1)
            pg = ((-gain + .012 * kl - .005 * entropy) * choice).sum() / denom
            vf = ((values.flatten() - v - adv).square() * valid).sum() / valid.sum().clamp_min(1)
            loss = pg + .5 * vf
            self.apply(loss)
            change = ((ratio - 1 - diff) * choice).sum() / denom
            stats.append(torch.stack((loss.detach(), change.detach(), vf.detach())))
        return stats

    def finish_update(self, stats, ready):
        self.delayed(ready)
        result = torch.stack(stats).mean(0).tolist()
        a.require(np.isfinite(result).all() and result[1] < .15, "unstable PPO update")
        group = self.opt.param_groups[0]
        factor = .75 if result[1] > .010 else 1.08 if result[1] < .0025 else 1.
        group["lr"] = min(.0001, max(.000005, group["lr"] * factor))
        return result


def train(folder):
    spec = read(folder/"block.json")
    _, champion = d.setup(spec["seed"])
    state, origin = load_source(spec)
    net = a.RNNAgent()
    net.load_state_dict(state["model"], strict=True)
    net.to(d.DEVICE).train()
    fixed = a.Policy(Path(os.environ["ROLAD_CK"])/ORIGINAL)
    a.require(fixed.id == origin, "reference drift")
    reference = fixed.model.to(d.DEVICE).requires_grad_(False)
    opt = torch.optim.Adam(net.parameters(), eps=1e-5)
    opt.load_state_dict(copy.deepcopy(state["optim"]))
    initial = state["global_step"]
    if initial == STEPS:
        opt.param_groups[0]["lr"] = .00003
    a.require(all(p.requires_grad and p in opt.state for p in net.parameters()), "untrained parameters")
    plan = dict(spec, assets=a.ASSETS, origin=origin, champion=champion, start_step=initial,
                adam_step=int(opt.state[next(net.parameters())]["step"].item()),
                start_lr=opt.param_groups[0]["lr"], lanes=10*d.BATCH, horizon=T,
                parameters=sum(p.numel() for p in net.parameters()), temperature=TEMP,
                device=torch.cuda.get_device_name(), code={n:a.hashfile(Path(__file__).with_name(n+".py"))
                for n in ("full_train", "duel_gpu", "league_fast", "second_train", "arena",
                          "pipeline", "rollout_graph")})
    write(folder/"plan.json", plan)
    mode = spec.get("pipeline", "serial")
    actor = net if mode in ("serial", "graph") else copy.deepcopy(net).requires_grad_(False)
    if actor is not net:
        accelerate(actor)
    accelerate(net)
    accelerate(reference)
    pipe = None
    if mode == "serial":
        trainers = [Trainer(net, opt, reference, spec["seed"])]
    else:
        from pipeline import Pipeline
        pipe = Pipeline(Trainer, net, actor, reference, opt, spec["seed"], mode)
        trainers = [t for t in (pipe.left, pipe.right) if t is not None]
    total = sum(t.size for t in trainers)
    a.require(total == plan["lanes"], "wrong lane count")
    began = time.monotonic()
    for n in range(1, spec["updates"]+1):
        before = time.monotonic()
        if pipe is None:
            batch = trainers[0].collect()
            collected = time.monotonic()
            loss = trainers[0].update(*batch, spec["minibatch"])
            del batch
            timings = dict(rollout_seconds=round(collected-before,3),
                           learn_seconds=round(time.monotonic()-collected,3), concurrent_seconds=0)
        else:
            loss, timings = pipe.run(spec["minibatch"])
        elapsed = time.monotonic() - began
        a.require(a.core.engine_errors() == 0, "engine errors")
        stop = (folder.parent/"STOP").exists()
        last = n == spec["updates"]
        if n == 1:
            changed = {k:0 for k in GROUPS}
            for key, x in net.state_dict().items():
                a.require(torch.isfinite(x).all(), "nonfinite update")
                changed[key.split(".")[0]] += int(not torch.equal(x.cpu(), state["model"][key]))
            a.require(all(changed.values()), "missing full-network update")
        counts = sum(t.g.count for t in trainers)
        moves = sum(t.moves for t in trainers)
        progress = dict(round=spec["round"], time=time.time(), update=n, target=spec["updates"],
                        games=int(counts[:, 1].sum()), by_match=counts.tolist(),
                        global_step=initial + n*T*total, moves=moves, pipeline=mode,
                        loss=loss, lr=opt.param_groups[0]["lr"], first_update_changed=changed,
                        decisions=sum(t.decisions for t in trainers).tolist(), errors=a.core.engine_errors(),
                        terminal_credit=dict(choices=sum(t.credits for t in trainers),
                                             cross_window=sum(t.carried for t in trainers)),
                        seconds=round(elapsed, 2), moves_per_second=round(moves/elapsed), **timings,
                        peak_mib=round(torch.cuda.max_memory_allocated()/2**20), complete=last, stop=stop)
        if last or stop or n == 1 or n % 8 == 0:
            save(folder, net, opt, plan, progress)
            print(progress, flush=True)
        write(folder/"train.json", progress)
        with (folder/"history.jsonl").open("a") as fp:
            print(a.canonical(progress), file=fp)
        if stop:
            break
    if pipe:
        pipe.close()


if __name__ == "__main__":
    train(Path(sys.argv[1]).resolve())
