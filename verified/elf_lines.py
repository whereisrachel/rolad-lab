"""Practice interventions. The policy sees the acting player's masked observation only."""
import arena as a

TRAPS = {14558127, 10045474}
PLANS = ("now", "second", "third", "hold", "starter", "follow", "sequence")


def width(obs):
    return len({int(r[3]) for r in obs["cards_"][0] if r[4] == 1 and r[2] == 3})


def timing(obs, rank):
    rows = obs["actions_"][0]
    skip = [i for i in rank if rows[i, 4] == 9]
    uses = [i for i in rank if rows[i, 4] == 8 and a.card(obs,i) in TRAPS]
    if uses and len(skip) == 1 and rank[0] in [*uses, *skip]:
        return uses[0], skip[0]


def alternative(obs, rank):
    rows = obs["actions_"][0]
    def key(i):
        return int(rows[i,4]), int(a.card(obs,i))
    first = key(rank[0])
    if rows[rank[0],3] != 1 or first[0] not in (3,4,8):
        return None
    return next((i for i in rank[1:] if key(i)[0] in (3,4,8)
                 and key(i) != first and key(i)[1] != 0), None)


class Line:
    def __init__(self, plan):
        a.require(plan in (*PLANS, "base"), "unknown treatment")
        self.plan = plan
        self.offers = self.openers = 0
        self.spent = False
        self.board = None
        self.changes = []

    def choose(self, obs, rank):
        turn = int(obs["global_"][0,4])
        act = rank[0]
        if turn == 1 and not self.spent:
            pair = timing(obs, rank)
            if pair:
                self.offers += 1
                if self.plan in PLANS[:4]:
                    target = PLANS.index(self.plan)+1
                    act = pair[0] if self.plan != "hold" and self.offers == target else pair[1]
                self.spent = act == pair[0]
        if turn == 2 and obs["actions_"][0,rank[0],3] == 1:
            if self.board is None:
                self.board = width(obs)
            other = alternative(obs,rank)
            if self.board >= 5 and other is not None:
                self.openers += 1
                if self.openers in {"starter":(1,), "follow":(2,), "sequence":(1,2)}.get(self.plan,()):
                    act = other
        if act != rank[0]:
            self.changes.append([turn,a.view(obs),rank[0],act])
        return act


def verify_pair(base, other, line):
    a.require(base["deal"] == other["deal"], "deal drift")
    for i,(x,y) in enumerate(zip(base["trace"],other["trace"])):
        if x != y:
            a.require(x[:3] == y[:3] and x[0] == 1 and line.changes and
                      line.changes[0] == [x[1],x[2],x[3],y[3]], "invalid intervention")
            return i
    a.require(base == other and not line.changes, "identical play drift")
    return None
