"""Information-set planner. Open deck lists. No real seed, unseen cards, opponent actions or memory."""

import math
import random
import statistics
from dataclasses import dataclass

import arena as a


@dataclass(frozen=True)
class State:
    # Player knows their initial five in draw order (as dealt) and own observations/choices.
    match: a.Match
    side: int
    opening: tuple
    history: tuple
    current: str


@dataclass(frozen=True)
class Budget:
    worlds: int = 4
    width: int = 3
    attempts: int = 12
    depth: int = 24  # 0 requires complete duels
    seed: int = 48112
    extra: int = 1


def propose(state, budget):
    """Independent of the table. All candidates see each accepted world."""
    rng = random.Random(
        a.canonical(["belief-v1", budget.seed, state.side, state.current, state.history])
    )
    for _ in range(budget.attempts):
        orders = tuple(
            a.shuffle(a.DECK[d], rng, state.opening if j == state.side else ())
            for j, d in enumerate(state.match.names)
        )
        yield orders, rng.randrange(1, 2**31)


def replay(state, proposal, models):
    e, o, tp = a.fresh(state.match, proposal, "counterfactual")
    mem = [p.zero() for p in models]
    h = 0
    for n in range(1, 1001):
        mem[tp], rank, _, _ = models[tp].predict(o, mem[tp], tp == state.match.seat)
        if tp == state.side:
            if h == len(state.history):
                if a.view(o) != state.current:
                    return None
                return e, mem, rank, n
            expected, act = state.history[h]
            if expected != a.view(o) or act not in rank:
                return None
            h += 1
        else:
            act = rank[0]
        o, tp, end = a.step(e, act, tp, n)
        if end is not None:
            return None
    raise a.Invalid("invalid belief replay")


def rollout(root, state, act, models, depth):
    e, mem, rank, n = root
    a.require(act in rank, "candidate drift")
    tp = state.side
    for offset in range(1000):
        o, tp, end = a.step(e, act, tp, n + offset)
        if end is not None:
            return (1.0 if end[0] == state.side else -1.0), True
        mem[tp], rank, value, _ = models[tp].predict(o, mem[tp], tp == state.match.seat)
        if depth and offset + 1 >= depth:
            return (value if tp == state.side else -value), False
        act = rank[0]
    raise a.Invalid("rollout cap")


def evaluate(state, models, budget):
    a.require(len(state.opening) == 5 and state.side in (0, 1), "bad seat or opening")
    a.require(
        2 <= budget.worlds <= budget.attempts
        and budget.width >= 2
        and budget.extra >= 0
        and budget.depth >= 0,
        "bad search budget",
    )
    proposals = []
    candidates = None
    for _attempt, world in enumerate(propose(state, budget), 1):
        root = replay(state, world, models)
        if root is None:
            continue
        if candidates is None:
            rank = root[2]
            candidates = rank[: budget.width]
            rest = rank[budget.width :]
            candidates += random.Random(state.current + str(budget.seed)).sample(
                rest, min(len(rest), budget.extra)
            )
        proposals.append(world)
        if len(proposals) == budget.worlds:
            break
    result = dict(
        accepted=len(proposals),
        attempts=_attempt,
        view=state.current,
        choice=None,
        rows=[],
        scores=[],
        terminal=0,
    )
    # Reject the whole decision if matching support is thin. No real-world fallback.
    if len(proposals) != budget.worlds or len(candidates) < 2:
        return result
    for world in proposals:
        paired = []
        for act in candidates:
            root = replay(state, world, models)
            a.require(root is not None, "accepted world failed deterministic replay")
            score, terminal = rollout(root, state, act, models, budget.depth)
            result["terminal"] += int(terminal)
            paired.append(score)
        result["rows"].append(paired)
    for act, values in zip(candidates, zip(*result["rows"], strict=True), strict=True):
        result["scores"].append(
            dict(
                action=act,
                mean=statistics.mean(values),
                se=statistics.stdev(values) / math.sqrt(len(values)),
            )
        )
    result["choice"] = max(result["scores"], key=lambda r: r["mean"])["action"]
    return result


class Planner:
    """One instance per acting side. Rejection uses that player's own observation history only."""

    def __init__(self, match, side, opening, models, budget, limit=1):
        self.match, self.side, self.opening = match, side, tuple(opening)
        self.models, self.budget, self.limit = models, budget, limit
        self.history = []
        self.decisions = []

    def choose(self, o, rank):
        sig = a.view(o)
        act = rank[0]
        if len(rank) > 1 and len(self.decisions) < self.limit:
            state = State(self.match, self.side, self.opening, tuple(self.history), sig)
            result = evaluate(state, self.models, self.budget)
            for row in result["scores"]:
                row["label"] = a.label(o, row["action"])
            result["baseline"] = rank[0]
            result["own_step"] = len(self.history)
            self.decisions.append(result)
            if result["choice"] is not None:
                act = result["choice"]
        self.history.append((sig, act))
        return act
