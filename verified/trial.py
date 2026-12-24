"""Bounded learner ablation. Both arms start with the same immutable policy and on-policy batch.
Only the second receives information-set teacher targets. Updates never enter the live checkpoint store.
"""

import argparse
import json
import os
import random
import time
from dataclasses import asdict
from pathlib import Path

import arena as a
import numpy as np
import torch
import torch.nn.functional as F
from buffer import Ledger
from league import series
from search import Budget, State, evaluate


def features(pilot, o, mem, opts):
    with torch.no_grad():
        fa, fs, mask, _ = pilot.model.encoder({k: torch.from_numpy(o[k]) for k in a.K})
        _, h = pilot.model.lstm(mem, fs)
    return h, fa, mask, opts


def action_loss(policy, row):
    (h, fa, mask, opts), act, adv, old = row
    logits = policy.actor(h, fa, mask)[0, opts]
    logp = F.log_softmax(logits, dim=0)
    oldlp = F.log_softmax(old, dim=0)
    ratio = torch.exp(logp[opts.index(act)] - oldlp[opts.index(act)])
    clipped = torch.clamp(ratio, 0.85, 1.15)
    return -torch.minimum(adv * ratio, adv * clipped) + 0.05 * torch.sum(oldlp.exp() * (oldlp - logp))


def teacher_loss(policy, item):
    (h, fa, mask, _), scores = item
    actions = [x["action"] for x in scores]
    logits = policy.actor(h, fa, mask)[0, actions]
    target = torch.softmax(torch.tensor([x["mean"] for x in scores]) / 0.4, 0)
    return -(target * F.log_softmax(logits, dim=0)).sum()


def fit(path, source, rows, teachers):
    p = a.Policy(source)
    params = list(p.model.actor.parameters())
    opt = torch.optim.AdamW(params, lr=1e-5, weight_decay=0)
    stats = []
    for _ in range(2):
        opt.zero_grad(set_to_none=True)
        loss = torch.stack([action_loss(p.model, row) for row in rows]).mean()
        extra = (
            torch.stack([teacher_loss(p.model, item) for item in teachers]).mean()
            if teachers
            else torch.tensor(0.0)
        )
        total = loss + 0.1 * extra
        a.require(bool(torch.isfinite(total)), "bad loss")
        total.backward()
        norm = torch.nn.utils.clip_grad_norm_(params, 0.5, error_if_nonfinite=True)
        opt.step()
        stats.append([float(loss.detach()), float(extra.detach()), float(norm)])
    tmp = path.with_suffix(".writing")
    torch.save(
        {
            "model": p.model.state_dict(),
            "optim": opt.state_dict(),
            "parent": p.id,
            "rows": len(rows),
            "teachers": len(teachers),
            "experimental": True,
        },
        tmp,
    )
    a.Policy(tmp)
    os.replace(tmp, path)
    return stats


def sample_game(match, w, models, rng):
    seat = match.seat
    base = models[seat]
    history = []
    picks = []

    def choose(tp, o, rank, logits):
        if tp != seat:
            return rank[0]
        return rng.choices(rank, weights=np.exp(logits[rank] - logits[rank[0]]).tolist())[0]

    def observe(tp, o, prev, rank, act, value, logits):
        if tp != seat:
            return
        if len(rank) > 1:
            # Selection depends only on the actor's own choices.
            picks.append(
                (
                    State(match, seat, w[0][seat][:5], tuple(history), a.view(o)),
                    features(base, o, prev, rank),
                    act,
                    value,
                    torch.tensor(logits[rank]),
                )
            )
        history.append((a.view(o), act))

    game = a.play(match, w, models, choose, observe)
    return game, picks


def train(folder, source, panel, seed, games, budget, minutes):
    start = time.monotonic()
    base = a.Policy(source)
    version = dict(
        schema=2,
        assets=a.ASSETS,
        model=base.id,
        panel=[p.id for p in panel],
        seed=seed,
        search=asdict(budget),
        rules="open lists, no ROLAD Pendulum Summons",
        code={p.name: a.hashfile(p) for p in Path(__file__).parent.glob("*.py")},
    )
    ledger = Ledger(folder / "training.db", version)
    records = []
    batch = {}
    rng = random.Random(seed)
    teacher_seconds = 0
    with (folder / "rollouts.jsonl").open("x") as log:
        for i in range(games):
            a.require(time.monotonic() - start < minutes * 60, "trial budget")
            seat = i % 2
            # Rotate the training adversary independently of the holdout panel.
            match = a.Match(a.OPPS[(i // 2) % len(a.OPPS)], seat)
            w = a.deal(match, "learner-" + str(seed), i)
            opp = panel[(i // 2) % len(panel)]
            models = [opp, opp]
            models[seat] = base
            game, picks = sample_game(match, w, models, rng)
            a.require(picks, "empty training game")
            selected = rng.sample(picks, min(12, len(picks)))
            for _, feature, act, value, old in selected:
                records.append((feature, act, float(2 * game["win"] - 1 - value), old))
            # Require all teacher worlds for both sides of the comparison.
            state, feature, *_ = picks[0]
            t = time.monotonic()
            res = evaluate(state, models, budget)
            teacher_seconds += time.monotonic() - t
            if res["choice"] is not None and len({v["mean"] for v in res["scores"]}) > 1:
                origin = [seed, i, match.foe, seat, state.current]
                ledger.ingest(
                    version,
                    [
                        dict(
                            origin=origin,
                            created=int(time.time()),
                            data=dict(i=i, view=state.current, scores=res["scores"]),
                        )
                    ],
                )
                batch[i] = (state.current, feature)
            print(
                a.canonical(dict(i=i, seat=seat, opp=opp.id, foe=match.foe, game=game, teaching=res)),
                file=log,
                flush=True,
            )
            print("training game", i, seat, len(picks), "accepted worlds", res["accepted"], flush=True)
    teachers = []
    for _, row in ledger.take(games):
        sig, feat = batch[row["i"]]
        a.require(row["view"] == sig, "row alignment")
        teachers.append((feat, row["scores"]))
    a.require(teachers, "zero accepted teacher targets")
    stats = dict(
        version=version,
        training_games=games,
        sampled_decisions=len(records),
        ledger=ledger.counts(),
        teacher_seconds=teacher_seconds,
        teacher_rows=len(teachers),
    )
    ledger.close()
    for arm, data in [("control", []), ("search", teachers)]:
        a.require(time.monotonic() - start < minutes * 60, "trial budget")
        t = time.monotonic()
        dst = folder / (arm + ".pt")
        stats[arm] = dict(
            losses=fit(dst, source, records, data), sha=a.hashfile(dst), seconds=time.monotonic() - t
        )
    left, right = [a.Policy(folder / (k + ".pt")) for k in ("control", "search")]
    a.require(
        any(
            not torch.equal(x, y)
            for x, y in zip(left.model.actor.parameters(), right.model.actor.parameters(), strict=True)
        ),
        "treatment produced identical weights",
    )
    stats["elapsed"] = time.monotonic() - start
    (folder / "training.json").write_text(json.dumps(stats, indent=2))
    return left, right


def main():
    p = argparse.ArgumentParser()
    for name in ("folder", "source", "train_foe", "eval_foe", "controls"):
        p.add_argument(name, type=Path)
    p.add_argument("--seed", default=8013, type=int)
    p.add_argument("--games", default=4, type=int)
    p.add_argument("--worlds", default=3, type=int)
    p.add_argument("--depth", default=0, type=int)
    p.add_argument("--minutes", default=10, type=int)
    p.add_argument("--eval-n", default=1, type=int)
    args = p.parse_args()
    folder, source, tr, ev, controls = [
        x.resolve() for x in [args.folder, args.source, args.train_foe, args.eval_foe, args.controls]
    ]
    a.require(
        2 <= args.games <= 200 and 1 <= args.minutes <= 60 and 2 <= args.worlds <= 32, "out of range"
    )
    a.init(os.environ["ROLAD_RUN"])
    evidence = json.loads((controls / "passed.json").read_text())
    a.require(
        evidence["assets"] == a.ASSETS
        and len(evidence["games"]) == 2
        and len(evidence["twins"]) == 3
        and len(set(map(a.fingerprint, evidence["twins"]))) == 1,
        "run the information and identity checks first",
    )
    a.require(len({a.hashfile(x) for x in [source, tr, ev]}) == 3, "training and holdout overlap")
    folder.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    try:
        arms = train(
            folder,
            source,
            [a.Policy(tr)],
            args.seed,
            args.games,
            Budget(args.worlds, 3, max(12, 3 * args.worlds), args.depth, args.seed + 7),
            args.minutes,
        )
        left = args.minutes - (time.monotonic() - started) / 60
        print(series(folder / "test", *arms, [a.Policy(ev)], args.eval_n, "trial", minutes=left))
    except Exception as e:
        (folder / "fault.json").write_text(json.dumps(dict(error=str(e))))
        raise


if __name__ == "__main__":
    main()
