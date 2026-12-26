"""GPU league. Shared frozen representation, independent actors, no privileged search."""
import argparse
import copy
import json
import os
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

import arena as a

DEVICE = "cuda"
ROOT = Path(__file__).resolve().parents[1]
BATCH = 32
HORIZON = 96
RATE = 0.00012
TEMPERATURE = 0.85


def write(path, data):
    tmp = path.with_suffix(".new")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False))
    os.replace(tmp, path)


def setup(seed):
    a.init(os.environ["ROLAD_RUN"])
    evidence = json.loads((ROOT / "private/pilot/controls2/passed.json").read_text())
    a.require(evidence["assets"] == a.ASSETS and len(evidence["twins"]) == 3 and
              len(set(map(a.fingerprint, evidence["twins"]))) == 1, "fixture or assets changed")
    p = a.Policy(Path(os.environ["ROLAD_CK"]) / "best.pt")
    manifest = json.loads((ROOT / "private/audit/checkpoint.json").read_text())
    a.require(p.id == manifest["best.pt"][1], "champion changed")
    torch.manual_seed(seed)
    return p.model.to(DEVICE).requires_grad_(False), p.id


def forbidden(obs, focus, reset):
    # Vector counterpart of arena.legal. Never modify the action features used by the encoder.
    x = obs["actions_"]
    active = x[:, :, 3] != 0
    counts = active.sum(1)
    a.require(np.array_equal(active, np.arange(x.shape[1]) < counts[:, None]) and
              np.all((counts > 0) == ~reset) and counts.max() < 128, "bad or capped menu")
    block = np.zeros_like(active)
    r, c = np.nonzero((x[:, :, 4] == 3) & focus[:, None] & active)
    if len(r):
        sp = x[r, c, 0].astype(int)
        a.require(sp.min() > 0, "ambiguous summon")
        cards = obs["cards_"][r, sp - 1]
        for j in np.flatnonzero(cards[:, 2] == 4):
            code = a.IDS.get(int(cards[j, 0]) * 256 + int(cards[j, 1]), 0)
            if code in a.PEND:
                block[r[j], c[j]] = True
    a.require(np.all((counts > block.sum(1)) | reset), "empty legal menu")
    return block


def tensor(x):
    return torch.as_tensor(x, device=DEVICE)


@torch.no_grad()
def encode(model, obs, memory, tp, reset):
    inp = {k: tensor(obs[k]) for k in a.K}
    fa, fs, mask, valid = model.encoder(inp)
    first = tensor(tp == 0)
    state = model.select(first, *memory)
    nxt, h = model.lstm(state, fs)
    mem = [model.select(first, nxt, memory[0]), model.select(first, memory[1], nxt)]
    keep = tensor(~reset)[:, None]
    mem = [tuple(z * keep for z in side) for side in mem]
    return mem, h, fa, mask, valid


def returns(v, sign, reward, end, reset, tail, lam=0.97):
    # All differences in ROLAD coordinates, then convert back to the acting player.
    adv = np.zeros_like(v)
    carry = np.zeros_like(tail)
    for i in reversed(range(len(v))):
        current = sign[i] * v[i]
        carry = np.where(reset[i], 0, np.where(end[i], sign[i]*reward[i],
                         tail + lam*carry) - current)
        adv[i] = sign[i]*carry
        tail = current
    return adv


class Games:
    def __init__(self, seed, batch=BATCH):
        self.batch = batch
        self.envs = []
        self.seats = []
        first = []
        for foe in a.OPPS:
            for seat in range(2):
                d1, d2 = a.Match(foe, seat).names
                env = a.ygoenv.make(task_id="YGOPro-v1", env_type="gymnasium", num_envs=batch,
                    num_threads=1, seed=seed + 101*len(self.envs), deck1=d1, deck2=d2,
                    max_options=128, n_history_actions=32, play_mode="self", async_reset=False,
                    greedy_reward=False, timeout=60, oppo_info=False, player=-1, max_steps=1000)
                self.envs.append(env)
                self.seats.extend([seat]*batch)
                first.append(env.reset())
        self.seats = np.asarray(self.seats)
        self.length = np.zeros(len(self.seats), dtype=int)
        self.reset = np.zeros(len(self.seats), dtype=bool)
        self.count = np.zeros((10, 2), int)
        self.observe(first)

    def observe(self, parts):
        self.obs = {k: np.concatenate([p[0][k] for p in parts]) for k in a.K}
        self.tp = np.concatenate([p[-1]["to_play"] for p in parts])
        self.focus = self.tp == self.seats
        a.require(a.core.engine_errors() == 0 and np.all((self.tp == 0) | (self.tp == 1)),
                  "native error")

    def step(self, acts):
        parts = [e.step(v) for e, v in zip(self.envs, np.split(acts, len(self.envs)), strict=True)]
        r, end, tr = (np.concatenate([p[k] for p in parts]) for k in (1,2,3))
        end = end.astype(bool)
        self.length += ~self.reset
        a.require(not tr.any() and self.length.max() < 1000 and
                  np.array_equal(np.abs(r), end.astype(float)) and not (self.reset & end).any(),
                  "invalid training terminal")
        wins = end & (self.focus == (r > 0))
        self.count[:, 0] += wins.reshape(-1, self.batch).sum(1)
        self.count[:, 1] += end.reshape(-1, self.batch).sum(1)
        self.length[end] = 0
        self.reset = end
        self.observe(parts)
        return r, end


class League:
    def __init__(self, model, games):
        self.net = model
        self.actors = [copy.deepcopy(model.actor).requires_grad_(True) for _ in range(2)]
        self.value = copy.deepcopy(model.critic).requires_grad_(True)
        self.params = list(torch.nn.ModuleList(self.actors + [self.value]).parameters())
        self.opt = torch.optim.Adam(self.params, lr=RATE, eps=1e-5)
        self.g = games
        self.mem = [model.init_rnn_state(len(games.seats), DEVICE) for _ in range(2)]
        self.steps = 0

    @torch.no_grad()
    def collect(self):
        g = self.g
        data = []
        history = []
        for _ in range(HORIZON):
            block = forbidden(g.obs, g.focus, g.reset)
            self.mem, h, fa, mask, valid = encode(self.net, g.obs, self.mem, g.tp, g.reset)
            side = tensor(g.focus)
            legal_mask = mask | tensor(block[:, :mask.size(1)])
            val = self.value(h).flatten()
            logits = torch.where(side[:,None], *(p(h, fa, mask) for p in self.actors))
            logits = (logits / TEMPERATURE).masked_fill(legal_mask, -1e9)
            noise = -torch.empty_like(logits).exponential_().log()
            act = (logits + noise).argmax(1)
            lp = F.log_softmax(logits, 1).gather(1, act[:,None]).flatten()
            cpu = torch.stack([act.float(), val, lp, valid.float()],1).cpu().numpy()
            a.require(np.isfinite(cpu).all() and np.array_equal(cpu[:,3] == 0, g.reset),
                      "invalid value or observation")
            live = ~g.reset
            self.steps += int(live.sum())
            focus, reset = g.focus, g.reset
            r, done = g.step(cpu[:,0].astype(np.int32))
            history.append((cpu[:,1], np.where(focus, 1., -1.).astype(np.float32), r, done, reset))
            data.append((h, fa, mask, legal_mask, side, act, lp, val))
        _, h, _, _, _ = encode(self.net, g.obs, self.mem, g.tp, g.reset)
        tail = self.value(h).flatten().cpu().numpy() * np.where(g.focus, 1., -1.)
        adv = returns(*(np.stack(x) for x in zip(*history)), tail)
        return data, adv, np.stack([~x[-1] for x in history])

    def update(self, data, adv, live):
        groups = {}
        for i, row in enumerate(data):
            groups.setdefault(row[1].size(1), []).append(i)
        stats = []
        for width, ids in groups.items():
            h, fa, mask, blocked, side, act, old, val = (torch.cat([data[i][j] for i in ids]) for j in range(8))
            A = tensor(adv[ids].reshape(-1))
            ix = tensor(np.flatnonzero(live[ids].reshape(-1)))
            for b in ix[torch.randperm(len(ix), device=DEVICE)].split(768):
                x, y, m, banned = h[b], fa[b], mask[b], blocked[b]
                logits = torch.where(side[b,None], *(p(x,y,m) for p in self.actors))
                def logprob(scores):
                    return F.log_softmax((scores / TEMPERATURE).masked_fill(banned, -1e9),1)
                new = logprob(logits)
                prior = logprob(self.net.actor(x,y,m))
                kl = (prior.exp()*(prior-new)).sum(1)
                ratio = (new.gather(1,act[b,None]).flatten() - old[b]).exp()
                advantage = A[b]
                gain = torch.minimum(advantage * ratio, advantage * ratio.clamp(.85,1.15))
                vf = (self.value(x).flatten() - (val[b]+advantage)).square().mean()
                train = (~banned).sum(1) > 1
                loss = ((0.08*kl - gain)*train).sum()/train.sum().clamp_min(1) + .5*vf
                self.opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.params, .7, error_if_nonfinite=True)
                self.opt.step()
                stats.append(torch.stack([loss.detach(),kl.mean().detach(),vf.detach()]))
        return torch.stack(stats).mean(0).tolist()

    def checkpoint(self, folder, number, config):
        path = folder / f"round-{number:04}.pt"
        tmp = path.with_suffix(".writing")
        torch.save(dict(experimental=True, plan=a.fingerprint(config), number=number,
                        actors=[p.state_dict() for p in self.actors], critic=self.value.state_dict(),
                        optimizer=self.opt.state_dict(), steps=self.steps, games=self.g.count.tolist()), tmp)
        os.replace(tmp,path)
        return path.name


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--updates", type=int, default=240)
    p.add_argument("--hours", type=float, default=2)
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    model, parent = setup(args.seed)
    plan = dict(parent=parent, assets=a.ASSETS, seed=args.seed, updates=args.updates,
                horizon=HORIZON, lanes=BATCH*10, lr=RATE, temp=TEMPERATURE, device=torch.cuda.get_device_name(),
                order=[[foe,s] for foe in a.OPPS for s in [0,1]], code=a.hashfile(__file__),
                arena=a.hashfile(a.__file__), hours=args.hours)
    write(out/"plan.json",plan)
    print(plan, flush=True)
    g = Games(args.seed)
    league = League(model,g)
    print("Training", flush=True)
    for n in range(1,args.updates+1):
        data, adv, live = league.collect()
        stats = league.update(data,adv,live)
        del data
        sec = time.monotonic()-start
        stop = sec >= args.hours*3600 or n == args.updates or (out/"STOP").exists()
        ck = league.checkpoint(out,n,plan) if n % 20 == 0 or stop else None
        row = dict(update=n, steps=league.steps, games=int(g.count[:,1].sum()), by_match=g.count.tolist(),
                   seconds=round(sec,2), steps_per_second=int(league.steps/sec), errors=a.core.engine_errors(),
                   loss=stats[0], kl=stats[1], value_mse=stats[2], saved=ck, finished=stop)
        write(out/"progress.json",row)
        with (out/"history.jsonl").open("a") as f:
            print(a.canonical(row),file=f)
        print(row,flush=True)
        if stop:
            break


if __name__ == "__main__":
    main()
