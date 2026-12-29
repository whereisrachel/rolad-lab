"""Serial YGOPro-v1 harness. Keep the real order and duel RNG in this module."""

from __future__ import annotations

import hashlib
import json
import os
import random
import sqlite3
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

HOME = Path(__file__).resolve().parents[1]
PORT = Path(os.environ.get("ROLAD_PORT", HOME / "port")).resolve()
sys.path.insert(0, str(PORT))
import ygoenv
from model import RNNAgent
from ygoai.utils import init_ygopro
from ygoenv.ygopro import ygopro_ygoenv as core

K = ("cards_", "global_", "actions_", "h_actions_")
FOCUS = "final-br"
OPPS = ("o_elfnote", "o_angelechy", "o_ladritual", "o_toon", "o_typhoon")
TRAPS = {14558127, 59438930, 94145021, 97268402, 42141493, 10045474, 40366667, 97045737, 6325660}


class Invalid(RuntimeError):
    pass


def require(ok, why):
    if not ok:
        raise Invalid(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(x):
    return digest(canonical(x).encode())


def hashfile(p):
    return digest(Path(p).read_bytes())


def view(o):
    return digest(b"".join(o[k].tobytes() for k in K))


def read_deck(p):
    main, extra = p.read_text(encoding="utf-8-sig").split("#extra")
    return tuple(
        tuple(int(x) for x in s.splitlines() if x.isdigit()) for s in (main, extra.split("!side")[0])
    )


def init(run):
    global RUN, DECK, IDS, NAMES, ENGINE, MAP, POOL, MODEL_CODE, PEND, ASSETS
    RUN = Path(run).resolve()
    os.chdir(RUN)
    torch.set_num_threads(1)
    torch.set_flush_denormal(True)
    torch.backends.cudnn.enabled = False
    torch.manual_seed(0)
    POOL = {}
    byname = {p.stem: read_deck(p) for p in (RUN / "decks").glob("*.ydk")}
    DECK = {k: v[0] for k, v in byname.items()}
    require(
        len(DECK[FOCUS]) == 53 and DECK[FOCUS].count(14558127) == 3 and len(byname[FOCUS][1]) == 15,
        "wrong focus deck",
    )
    codes = RUN / "code_list_ours.txt"
    IDS = {i: int(x.split()[0]) for i, x in enumerate(codes.read_text().splitlines(), 1)}
    index = {c: i for i, c in IDS.items()}
    for name, (m, e) in byname.items():
        require(
            40 <= len(m) <= 60 and len(e) <= 15 and all(0 < index.get(x, 1000) < 999 for x in m + e),
            "untrained or ambiguous ID / invalid list " + name,
        )
    db = Path(sys.modules["ygoai.utils"].__file__).resolve().parents[1] / "assets/locale/en/cards.cdb"
    if sys.platform == "win32":
        # Native SQLite opens a database per worker. Avoid reader-lock
        # contention on Windows with a byte-identical private startup copy.
        with tempfile.TemporaryDirectory(prefix="rolad-card-") as td:
            local = Path(td) / "cards.cdb"
            local.write_bytes(db.read_bytes())
            require(hashfile(local) == hashfile(db), "database copy mismatch")
            decks = {p.stem: str(p) for p in (RUN / "decks").glob("*.ydk")}
            core.init_module(str(local), str(codes), decks)
    else:
        init_ygopro("YGOPro-v1", "english", str(RUN / "decks"), str(codes))
    ENGINE = hashfile(core.__file__)
    MAP = hashfile(codes)
    MODEL_CODE = hashfile(PORT / "model.py")
    with sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True) as c:
        NAMES = dict(c.execute("select id,name from texts"))
        PEND = {i for (i,) in c.execute("select id from datas where type & 16777216")}
    ASSETS = fingerprint(
        [
            byname,
            hashfile(db),
            MAP,
            MODEL_CODE,
            ENGINE,
            [(p.name, hashfile(p)) for p in sorted((RUN / "script").glob("*.lua"))],
        ]
    )
    require(core.engine_errors() == 0, "unclean engine")


@dataclass(frozen=True)
class Match:
    foe: str
    seat: int
    focus: str = FOCUS

    @property
    def names(self):
        return (self.focus, self.foe) if self.seat == 0 else (self.foe, self.focus)


def shuffle(cards, rng, hand=(), stress=False):
    rest = list(cards)
    for c in hand:
        rest.remove(c)
    for _ in range(500):
        rng.shuffle(rest)
        order = tuple(hand) + tuple(rest)
        if not stress or TRAPS.intersection(order[:5]):
            return order
    raise Invalid("unachievable hand-trap constraint")


def deal(match, split, i, stress=False):
    # This namespace is disjoint from every search proposal and action RNG.
    rng = random.Random(canonical(["real", split, i, match.foe, match.seat]))
    orders = tuple(
        shuffle(DECK[name], rng, stress=stress and j != match.seat)
        for j, name in enumerate(match.names)
    )
    return orders, rng.randrange(1, 2**31)


# At max_steps the native engine can return a synthetic LP win as a normal
# terminal. Full evaluations need room for long games and must stop short of it.
DEFAULT_LIMIT = 1000
FULL_EVAL_LIMIT = 8192


def fresh(match, world, slot, *, engine_limit=DEFAULT_LIMIT):
    orders, seed = world
    d1, d2 = match.names
    require(type(engine_limit) is int and engine_limit in (DEFAULT_LIMIT, FULL_EVAL_LIMIT),
            "unsupported engine limit")
    key = (d1, d2, slot, engine_limit)
    if key not in POOL:
        POOL[key] = ygoenv.make(
            task_id="YGOPro-v1",
            env_type="gymnasium",
            num_envs=1,
            num_threads=1,
            seed=91,
            deck1=d1,
            deck2=d2,
            max_options=128,
            n_history_actions=32,
            play_mode="self",
            async_reset=False,
            greedy_reward=False,
            timeout=60,
            oppo_info=False,
            player=-1,
            max_steps=engine_limit,
        )
    e = POOL[key]
    try:
        for j, d in enumerate(match.names):
            require(Counter(orders[j]) == Counter(DECK[d]), "invalid forced order")
            core.set_forced_hand(j, list(map(int, orders[j])))
        core.set_duel_seed(int(seed))
        o, info = e.reset()
    finally:
        core.set_duel_seed(-1)
        core.set_forced_hand(0, [])
        core.set_forced_hand(1, [])
    require(core.engine_errors() == 0, "engine reset fault")
    return e, o, int(info["to_play"][0])


def step(e, act, tp, n):
    start = time.monotonic()
    o, r, end, tr, info = e.step(np.array([act], np.int32))
    require(time.monotonic() - start < 59, "timeout")
    require(core.engine_errors() == 0, "engine exception")
    require(not tr[0] and n < 1000, "truncation or engine LP limit")
    require(np.isfinite(r[0]), "nonfinite reward")
    result = None
    if end[0]:
        require(abs(float(r[0])) == 1, "ambiguous end or draw")
        result = (tp if r[0] > 0 else 1 - tp, int(info["win_reason"][0]))
    return o, int(info["to_play"][0]), result


def card(o, i):
    row = o["actions_"][0, i]
    sp = int(row[0])
    c = o["cards_"][0, sp - 1] if sp else row[1:3]
    return IDS.get(int(c[0]) * 256 + int(c[1]), 0)


def label(o, i):
    row = o["actions_"][0, i]
    verb = (
        "choose",
        "set",
        "reposition",
        "special summon",
        "summon",
        "set monster",
        "attack",
        "direct attack",
        "activate",
        "cancel",
    )[int(row[4])]
    return f"{verb} {NAMES.get(card(o, i), '')} [{i}]".replace("  ", " ")


def legal(o, restrict=True):
    actions = o["actions_"][0]
    valid = np.flatnonzero(actions[:, 3])
    require(
        0 < len(valid) < 128 and np.array_equal(valid, np.arange(len(valid))),
        "empty, truncated or sparse menu",
    )
    result = []
    for i in valid.tolist():
        row = actions[i]
        if restrict and row[4] == 3:
            sp = int(row[0])
            require(sp > 0, "ambiguous special summon")
            if o["cards_"][0, sp - 1, 2] == 4 and card(o, i) in PEND:
                continue
        result.append(i)
    require(result, "no allowed option")
    return result


class Policy:
    def __init__(self, path):
        self.id = hashfile(path)
        ck = torch.load(path, map_location="cpu", weights_only=True)
        self.model = RNNAgent()
        self.model.load_state_dict(ck.get("model", ck), strict=True)
        self.model.eval()
        require(all(torch.isfinite(x).all() for x in self.model.parameters()), "bad checkpoint")

    def zero(self):
        return self.model.init_rnn_state(1, torch.device("cpu"))

    @torch.no_grad()
    def predict(self, o, mem, restrict=True):
        obs = {k: torch.from_numpy(o[k]) for k in K}
        fa, fs, mask, valid = self.model.encoder(obs)
        nxt, h = self.model.lstm(mem, fs)
        logits = self.model.actor(h, fa, mask)[0]
        val = float(self.model.critic(h)[0, 0])
        opts = legal(o, restrict)
        require(
            bool(valid[0]) and np.isfinite(val) and torch.isfinite(logits[opts]).all(), "bad prediction"
        )
        scores = logits.numpy()
        return nxt, sorted(opts, key=lambda i: -float(scores[i])), val, scores


def play(match, world, pilots, choose=None, record=None):
    """Each policy only receives its own inputs. Optional callback never receives the real world."""
    e, o, tp = fresh(match, world, "table")
    mem = [p.zero() for p in pilots]
    trace = []
    for n in range(1, 1001):
        pilot = pilots[tp]
        prev = mem[tp]
        mem[tp], rank, v, logits = pilot.predict(o, prev, tp == match.seat)
        act = rank[0] if choose is None else choose(tp, o, rank, logits)
        require(act in rank, "invalid choice")
        if record is not None:
            record(tp, o, prev, rank, act, v, logits)
        trace.append([tp, int(o["global_"][0, 4]), view(o), act, label(o, act)])
        o, tp, end = step(e, act, tp, n)
        if end is not None:
            return dict(
                win=int(end[0] == match.seat),
                reason=end[1],
                moves=n,
                trace=trace,
                replay=fingerprint(trace),
                deal=fingerprint(world),
            )
    raise Invalid("unresolved game")
