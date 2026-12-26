"""Isolated CPU gameplay with the verified trainer's 64-step collection path."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import numpy as np
import torch
from full_train import a, d, Trainer, T
from league_fast import ParallelGames


def replay(seed, windows):
    """Verify every pre-action observation, actor, reset, legal mask and outcome."""
    g = ParallelGames(seed, 2)
    for block in windows:
        moves = np.frombuffer(base64.b64decode(block["actions"], validate=True),
                              dtype=np.uint8).reshape(T,len(g.seats))
        streams = [hashlib.sha256() for _ in range(7)]
        rewards = hashlib.sha256()
        for move in moves:
            banned = (g.obs["actions_"][:,:,3]==0) | d.forbidden(g.obs,g.focus,g.reset)
            banned[g.reset,0] = False
            a.require(not banned[np.arange(len(move)),move].any(), "illegal replay")
            for h,x in zip(streams, (*[g.obs[k] for k in a.K],g.tp==0,g.reset,banned), strict=True):
                h.update(x.tobytes())
            g.send_moves(move.astype(np.int32))
            r,end=g.receive_moves()
            rewards.update(r.astype("<f4").tobytes()+end.tobytes())
        a.require([h.hexdigest() for h in streams]==block["views"], "observation drift")
        a.require(rewards.hexdigest()==block["rewards"], "result drift")
    return int(g.count[:,1].sum())


def play(actor, anchor, index, count):
    seed = 157211+index*7919
    torch.manual_seed(seed)
    d.BATCH = 2
    trainer = Trainer(actor,None,anchor,seed)
    g = trainer.g
    # Take two of the regular 32 roles per opponent/seat, rotated by shard.
    roles=np.tile([index%16,16+(index*7+3)%16],10)
    hard=(np.arange(20)<8)&(g.seats==1)
    trainer.learner=roles < np.where(hard,28,22)
    trainer.frozen=d.tensor(roles%4==0)
    receive=g.receive_moves
    def observe():
        r,end=receive()
        rewards.update(r.astype("<f4").tobytes()+end.tobytes())
        return r,end
    g.receive_moves=observe
    windows=[]
    started=time.monotonic()
    for _ in range(count):
        rewards=hashlib.sha256()
        before=time.monotonic()
        start,data,ready=trainer.collect()
        elapsed=time.monotonic()-before
        for x in data[8:]:
            a.require(bool(torch.isfinite(x).all()),"nonfinite policy")
        a.require(a.core.engine_errors()==0,"engine failed")
        actions=data[7].numpy().astype(np.uint8)
        views=[hashlib.sha256(x.numpy().tobytes()).hexdigest() for x in data[:7]]
        windows.append(dict(actions=base64.b64encode(actions.tobytes()).decode(),
                            rewards=rewards.hexdigest(),views=views,
                            seconds=round(elapsed,5),choices=int(data[10].sum()),
                            moves=int((~data[5]).sum())))
    seconds=time.monotonic()-started
    games=int(g.count[:,1].sum())
    a.require(sum(x["moves"] for x in windows)==trainer.moves,"bad move count")
    verify=time.monotonic()
    a.require(replay(seed,windows)==games,"terminal drift")
    return dict(seed=seed,index=index,windows=windows,seconds=round(seconds,5),
                replay_seconds=round(time.monotonic()-verify,5),games=games,
                moves=trainer.moves,errors=a.core.engine_errors(),training=False)


if __name__=="__main__":
    actor,anchor=map(lambda s: Path(s).resolve(),sys.argv[1:3])
    index,count=map(int,sys.argv[3:5])
    a.require(0<=index<32 and 1<=count<=4 and T==64,"invalid benchmark")
    a.init(os.environ["ROLAD_RUN"])
    d.DEVICE="cpu"
    policy,ref=a.Policy(actor),a.Policy(anchor)
    report=play(policy.model.requires_grad_(False),ref.model.requires_grad_(False),index,count)
    print("NATIVE "+json.dumps(dict(report,actor=policy.id,anchor=ref.id,engine=a.ENGINE,
                                   assets=a.ASSETS),separators=(",",":")),flush=True)
