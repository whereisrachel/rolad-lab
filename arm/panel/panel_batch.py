"""Portable, inference-only batches. The caller alone selects the checkpoint and panel."""
from io import BytesIO
import hashlib
import json
import struct
import torch
import arena as a
import deck_matrix as dm
import deck_games as games

MAX_INPUT = 96 << 20
MAX_REPLY = 4 << 20
VERSION = "native-panel-1"


def weights(state):
    h = hashlib.sha256()
    for name, tensor in sorted(state.items()):
        h.update(name.encode())
        h.update(tensor.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def jobs_for(stage, arm, batch):
    dm.check(arm in dm.ARMS and type(batch) is int and 0 <= batch < 100, "bad panel range")
    jobs = []
    for foe, seat, i in dm.schedule("test", batch):
        match = a.Match(foe, seat, "trial-"+arm)
        deal = dm.order(stage, foe, seat, i, a.DECK[foe], a.DECK[match.focus])
        jobs.append((match, deal, i))
    return jobs


def pack(models, stage, arm, batches, seed, binding):
    states = [net.state_dict() for net in models]
    request = dict(version=VERSION, stage=stage, arm=arm, batches=list(batches),
                   seed=seed, binding=binding, models=[weights(s) for s in states])
    validate(request)
    stream = BytesIO()
    torch.save(dict(request=request, states=states), stream)
    data = stream.getvalue()
    dm.check(len(data) <= MAX_INPUT, "oversized input")
    return request, struct.pack(">I",len(data)) + hashlib.sha256(data).digest() + data


def validate(q):
    ids = q["batches"]
    dm.check(q["version"] == VERSION and q["arm"] in dm.ARMS and
             isinstance(q["stage"],str) and (q["stage"] == "ci-panel" or
             (len(q["stage"]) <= 48 and q["stage"].endswith("/dev"))) and
             type(q["seed"]) is int and len(q["models"]) == 3 and 1 <= len(ids) <= 16
             and all(type(i) is int and 0 <= i < 100 for i in ids)
             and len(set(ids)) == len(ids), "invalid job")


def execute(stream, guard, allow_private=False):
    size, = struct.unpack(">I", stream.read(4))
    dm.check(0 < size <= MAX_INPUT, "bad size")
    checksum, data = stream.read(32), stream.read(size)
    dm.check(len(data) == size and checksum == hashlib.sha256(data).digest(), "input drift")
    payload = torch.load(BytesIO(data), map_location="cpu", weights_only=True)
    q = payload["request"]
    validate(q)
    dm.check((q["stage"] == "ci-panel") != allow_private, "wrong execution domain")
    dm.check(q["models"] == [weights(s) for s in payload["states"]], "wrong models")
    nets = []
    for state in payload["states"]:
        net = a.RNNAgent().eval().requires_grad_(False)
        net.load_state_dict(state, strict=True)
        nets.append(net)
    output = []
    for b in q["batches"]:
        guard()
        jobs = jobs_for(q["stage"], q["arm"], b)
        records = games.play(jobs, nets[0], nets[1:], False, q["seed"], guard)
        output.append([g.record for g in records])
    return a.canonical(dict(request=a.fingerprint(q), rows=output)).encode()


def verify(q, reply, guard):
    validate(q)
    dm.check(0 < len(reply) <= MAX_REPLY, "bad response size")
    result = json.loads(reply)
    dm.check(result["request"] == a.fingerprint(q) and
             len(result["rows"]) == len(q["batches"]), "unbound response")
    for b, rows in zip(q["batches"], result["rows"], strict=True):
        jobs = jobs_for(q["stage"], q["arm"], b)
        dm.check(len(rows) == 20, "partial panel")
        for (m, w, i), row in zip(jobs, rows, strict=True):
            dm.check((row["foe"],row["seat"],row["i"]) == (m.foe,m.seat,i)
                     and row["deal"] == a.fingerprint(w) and type(row["win"]) is int
                     and row["win"] in (0,1) and 0 < len(row["actions"]) < 2*games.LIMIT,
                     "misassigned record")
            games.replay(m, w, row, guard)
    return result["rows"]
