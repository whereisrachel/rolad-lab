"""Replay inference on the AMD GPU with a host-selected, exact menu width."""
import torch
from torch.nn import functional as F

from duel_gpu import a


def bucket(n):
    a.require(0 <= n < 128, "bad graph menu")
    return next(w for w in (16, 24, 32, 48, 64, 96, 128) if w >= n)


def encode_width(enc, obs, width):
    # Same operations and BF16 boundary as the validated port. Computing width
    # on the host removes the device scalar read forbidden during graph capture.
    cards, glob, acts, hist = (obs[k] for k in a.K)
    b = len(glob)
    with torch.autocast("cuda", dtype=torch.bfloat16, cache_enabled=False):
        x = enc.card_encoder(enc.embed_id(cards[:, :, :2]), cards[:, :, 2:], None)
        x = torch.cat((enc.g_card_embed.expand(b, 1, enc.c), x), 1)
        for layer in enc.card_layers:
            x = layer(x, None)
        x = enc.card_ln(x)
        g = enc.global_fc(enc.global_encoder(glob))
        g = enc.global_ln2(g + enc.global_glu(enc.global_ln1(g)))
        h = hist.long()
        mask = h[:, :, 3] == 0
        mask = torch.cat((torch.zeros_like(mask[:, :1]), mask[:, 1:]), 1)
        features = enc.action_encoder(h[..., 3:12]) + [
            enc.h_id_fc(enc.embed_id(h[..., 1:3])), enc.h_turn(h[..., 12]), enc.h_phase(h[..., 13])]
        h = enc.h_fc(enc.h_ln(torch.cat(features, -1)))
        history = enc.h_ln2(enc.h_layer(h, mask)[:, 0])
        menu = acts[:, :width].long()
        lookup = torch.cat((enc.na_card_embed.expand(b, 1, enc.c), x[:, 1:]), 1)
        chosen = lookup[torch.arange(b, device=acts.device)[:, None], menu[..., 0]]
        features = enc.action_encoder(menu[..., 3:]) + [enc.a_id_fc(enc.embed_id(menu[..., 1:3]))]
        z = enc.a_fc(enc.a_ln(torch.cat(features, -1)))
        z = z + enc.a_out_fc(F.silu(enc.a_card_fc(chosen)) * z)
        mask = menu[..., 3] == 0
        mask = torch.cat((torch.zeros_like(mask[:, :1]), mask[:, 1:]), 1)
        keep = (~mask).to(z.dtype)
        pooled = (enc.a_g_fc(z) * keep[:, :, None]).sum(1) / keep.sum(1, keepdim=True)
        state = enc.state_ln(enc.state_glu(torch.cat((x[:, 0], g, history, pooled), -1)))
    return z.float(), state.float(), mask, glob[:, -1] == 0


def flat_step(model, obs, memory, first, done, width):
    fa, fs, mask, valid = encode_width(model.encoder, obs, width)
    left, right = memory[:2], memory[2:]
    nxt, hidden = model.lstm(model.select(first, left, right), fs)
    merged = model.select(first, nxt, left) + model.select(first, right, nxt)
    reset = tuple(torch.where(done[:, None], torch.zeros_like(x), x) for x in merged)
    return (*reset, model.actor(hidden, fa, mask), model.critic(hidden), valid)


class Inference:
    """One capture stream, one graph per warmed shape. Never retain graph storage."""
    def __init__(self, actor, fixed):
        self.models = actor, fixed
        self.cache = {}
        self.pool = torch.cuda.graph_pool_handle()
        self.capturing = True

    @torch.no_grad()
    def __call__(self, obs, mem, ref, first, done, n):
        width = bucket(n)
        x = (*obs.values(), *mem[0], *mem[1], *ref[0], *ref[1], first, done)
        check = width not in self.cache
        if check:
            ordinary = [model.step(obs, *m, first, done)
                        for model, m in zip(self.models, (mem, ref))]
            if not self.capturing or width > 32:
                # Rare large menus run eagerly. Retaining their graphs competes
                # with the recurrent backward pass for dedicated video memory.
                (m, logits, v, valid), (r, logits2, _, ok) = ordinary
                return m, logits, v, valid, r, logits2, ok
            inputs = tuple(t.clone() for t in x)
            def compute():
                o = dict(zip(a.K, inputs[:4]))
                return tuple(flat_step(net, o, inputs[j:j+4], *inputs[-2:], width)
                             for net, j in zip(self.models, (4, 8)))
            compute()
            graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(graph, stream=torch.cuda.current_stream(), pool=self.pool):
                results = compute()
            self.cache[width] = graph, inputs, results
        graph, inputs, results = self.cache[width]
        for target, source in zip(inputs, x, strict=True):
            target.copy_(source)
        graph.replay()
        out = []
        for i, result in enumerate(results):
            if check:
                m, log, val, valid = ordinary[i]
                for expected, actual in zip((*m[0], *m[1], log, val, valid), result, strict=True):
                    a.require(torch.equal(expected, actual), "captured policy differs from eager inference")
            z = tuple(t.clone() for t in result)
            out.append(((z[:2], z[2:4]), *z[4:]))
        (m, logits, v, valid), (r, logits2, _, ok) = out
        return m, logits, v, valid, r, logits2, ok
