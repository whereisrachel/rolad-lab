"""Information-set planner. Open deck lists. No real seed, unseen cards, opponent actions or memory."""

import math
import random
import statistics
from collections import Counter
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
    draw: tuple = ()
    exposed: tuple = ()
    sets: int = 0

    @classmethod
    def observe(cls, match, side, opening, history, o):
        """Use only this player's observation. Hints bias proposals, never acceptance."""
        opening = tuple(opening)
        hand, exposed = [], []
        sets = 0
        for c in o["cards_"][0]:
            code = a.IDS.get(256 * int(c[0]) + int(c[1]))
            if c[4] and c[2] == 4 and not code:
                sets += 1
            if not code:
                continue
            if not c[4] and c[2] == 2:
                hand.append(code)
            if (
                c[4]
                and c[2] in (3, 4, 5, 6)
                and c[5] in (1, 4, 5)
                and code in a.DECK[match.names[1 - side]]
            ):
                exposed.append((int(c[2]), int(c[3]), code))
        draw = ()
        if side == 1 and o["global_"][0, 4] == 2:
            added = list((Counter(hand) - Counter(opening)).elements())
            if (
                len(added) == 1
                and added[0] in a.DECK[match.names[side]]
                and opening.count(added[0]) < a.DECK[match.names[side]].count(added[0])
            ):
                draw = tuple(added)
        return cls(match, side, opening, tuple(history), a.view(o), draw, tuple(exposed), sets)


# Hints from the open lists only. Reserve slots for interaction when
# multiple starters would usually make a very different end board.
STARTERS = {
    "o_elfnote": (13597785, 90875418, 97556336, 10266279),
    "o_angelechy": (13068112, 80565021, 35726888),
    "o_ladritual": (98684220, 80565021, 13068112),
    "o_toon": (45536531, 89997728, 91500017, 7293697),
    "o_typhoon": (80538047, 54143349, 20508881),
}
SETTABLE = {10045474, 14883228, 30271097, 48130397, 53094821, 6325660, 40366667, 97045737}


def hypothesis(state, rng, i):
    # The earliest graveyard cards are often starters or costs. Sometimes they
    # are mills instead. Mix in unconstrained hands as well as other zones.
    if not state.exposed or i % 6 == 5:
        return ()
    deck = a.DECK[state.match.names[1 - state.side]]
    grave = [c for zone, _, c in sorted(state.exposed) if zone == 5]
    pool = list(dict.fromkeys(grave + [c for _, _, c in state.exposed]))
    starts = [c for c in STARTERS.get(state.match.names[1 - state.side], ()) if c in pool]
    if starts and i % 6 < 4:
        known = starts[:1]
        if i % 6 in (0, 1, 2) and 35726888 in grave and 35726888 not in known:
            known.append(35726888)
        elif i % 6 == 1 and len(starts) > 1:
            known.append(rng.choice(starts[1:]))
        rest = list(deck)
        for code in known:
            rest.remove(code)
        backrow = [c for c in rest if c in SETTABLE]
        sets = rng.sample(backrow, min(state.sets, len(backrow), 5 - len(known)))
        for code in sets:
            rest.remove(code)
        reactive = [c for c in rest if c in a.TRAPS and (i % 6 not in (0, 1, 2) or c not in SETTABLE)]
        if len(reactive) >= 5 - len(known) - len(sets):
            hand = known + sets + rng.sample(reactive, 5 - len(known) - len(sets))
            rng.shuffle(hand)
            return tuple(hand)
    known = pool[:1]
    if len(pool) > 1 and i % 6 in (1, 2, 3):
        known += rng.sample(pool[1:], min(len(pool) - 1, 1 + (i % 6 == 3)))
    if i % 6 == 4:
        known = rng.sample(pool, min(len(pool), 2))
    rest = list(deck)
    for code in known:
        rest.remove(code)
    if i % 6 in (0, 1, 2):
        inert = [c for c in rest if c not in pool]
        if len(inert) >= 5:
            rest = inert
    hand = known + rng.sample(rest, 5 - len(known))
    rng.shuffle(hand)
    return tuple(hand)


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
    for i in range(budget.attempts):
        prefix = state.opening + state.draw
        guess = hypothesis(state, rng, i)
        orders = tuple(
            a.shuffle(a.DECK[d], rng, prefix if j == state.side else guess)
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
    hands = set()
    candidates = None
    for _attempt, world in enumerate(propose(state, budget), 1):
        opponent_hand = tuple(sorted(world[0][1 - state.side][:5]))
        if opponent_hand in hands:
            continue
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
        hands.add(opponent_hand)
        if len(proposals) == budget.worlds:
            break
    result = dict(
        accepted=len(proposals),
        distinct_hands=len(hands),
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
            state = State.observe(self.match, self.side, self.opening, self.history, o)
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
