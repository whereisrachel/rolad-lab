"""Continue a saved local league with concurrent game engines and a frozen mixed precision encoder."""
import argparse
import json
import time
import torch
import numpy as np
from pathlib import Path
import duel_gpu as d
from duel_gpu import a, write


class ParallelGames(d.Games):
    def send_moves(self, acts):
        for e, v in zip(self.envs, np.split(acts, len(self.envs)), strict=True):
            e.send(v)

    def step(self, acts):
        self.send_moves(acts)
        return self.receive_moves()

    def receive_moves(self):
        batch = getattr(self, "batch", d.BATCH)
        parts = [e.recv() for e in self.envs]
        for p in parts:
            a.require(np.array_equal(p[-1]["env_id"], np.arange(batch)), "lane order changed")
        r, end, tr = (np.concatenate([p[k] for p in parts]) for k in (1,2,3))
        end = end.astype(bool)
        self.length += ~self.reset
        invalid = tr.astype(bool) | (self.length >= 1000) | (np.abs(r) != end.astype(float)) | (self.reset & end)
        if invalid.any():
            i = int(np.flatnonzero(invalid)[0])
            raise a.Invalid(f"invalid training terminal lane={i} length={self.length[i]} "
                            f"reward={r[i]} end={end[i]} truncated={tr[i]} reset={self.reset[i]}")
        wins = end & (self.focus == (r > 0))
        self.count[:, 0] += wins.reshape(-1, batch).sum(1)
        self.count[:, 1] += end.reshape(-1, batch).sum(1)
        self.length[end] = 0
        self.reset = end
        self.observe(parts)
        return r, end


def accelerate(model):
    enc = model.encoder
    full = enc.forward
    def fast(obs):
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
            fa, fs, mask, valid = full(obs)
        return fa.float(), fs.float(), mask, valid
    enc.forward = fast


def main():
    p = argparse.ArgumentParser()
    p.add_argument("resume",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--seed",type=int,required=True)
    args = p.parse_args()
    src = args.resume.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    plan = json.loads((src.parent/"plan.json").read_text())
    ck = torch.load(src, map_location="cpu",weights_only=True)
    model, parent = d.setup(args.seed)
    a.require(ck["plan"] == a.fingerprint(plan) and ck["experimental"] and
              plan["seed"] != args.seed and plan["assets"] == a.ASSETS and plan["parent"] == parent and
              plan["code"] == a.hashfile(d.__file__) and plan["arena"] == a.hashfile(a.__file__),
              "bad predecessor")
    plan.update(seed=args.seed, source=a.hashfile(src), inherited=ck["number"],
                acceleration=a.hashfile(__file__), precision="encoder bf16, heads fp32")
    write(out/"plan.json",plan)
    print(plan,flush=True)
    accelerate(model)
    g = ParallelGames(args.seed)
    g.count[:] = ck["games"]
    league = d.League(model,g)
    league.steps = ck["steps"]
    league.value.load_state_dict(ck["critic"])
    for actor, state in zip(league.actors, ck["actors"],strict=True):
        actor.load_state_dict(state)
    league.opt.load_state_dict(ck["optimizer"])
    t0 = time.monotonic()
    for n in range(ck["number"]+1, plan["updates"]+1):
        t = time.monotonic()
        data, adv, live = league.collect()
        t1 = time.monotonic()
        stats = league.update(data,adv,live)
        del data
        sec = time.monotonic()-t0
        stop = sec >= plan["hours"]*3600 or n == plan["updates"] or (out/"STOP").exists()
        save = league.checkpoint(out,n,plan) if n % 20 == 0 or stop else None
        row = dict(update=n, steps=league.steps, games=int(g.count[:,1].sum()), by_match=g.count.tolist(),
                   seconds=round(sec,2), steps_per_second=int((league.steps-ck["steps"])/sec),
                   play_s=round(t1-t,2), update_s=round(time.monotonic()-t1,2),
                   errors=a.core.engine_errors(),loss=stats[0],kl=stats[1],value_mse=stats[2],
                   saved=save,finished=stop)
        write(out/"progress.json",row)
        with (out/"history.jsonl").open("a") as f:
            print(a.canonical(row),file=f)
        print(n,row["games"],row["steps_per_second"],row["play_s"],row["update_s"],save,flush=True)
        if stop:
            break


if __name__ == "__main__":
    main()
