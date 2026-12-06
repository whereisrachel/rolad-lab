# PyTorch port of YGO Agent's RNNAgent (ygoai/rl/jax/agent.py, version 2, noam=True, film=True, lstm) so it can train on an AMD
# graphics card under Windows (AMD supports only PyTorch there). Parameter layout mirrors the flax tree so trained weights convert
# 1:1 (see convert.py). Dec 2026, for the ROLAD project.
import math
import torch
import torch.nn as nn
import torch.nn.functional as F


class SafeEmbedding(nn.Embedding):
    """nn.Embedding that clamps out-of-range ids (JAX returns NaN there; torch would crash, on GPU fatally)."""
    def forward(self, x):
        return super().forward(x.long().clamp(0, self.num_embeddings - 1))


def decode_id(x):  # (..., 2) bytes -> id
    return x[..., 0].long() * 256 + x[..., 1].long()


def make_bin_params(x_max=12000, n_bins=32, sig_bins=24):
    p1 = torch.linspace(0, 8000, sig_bins + 1)[1:]
    p2 = torch.linspace(8000, x_max, n_bins - sig_bins + 1)[1:]
    points = torch.cat([p1, p2])
    intervals = torch.cat([points[0:1], points[1:] - points[:-1]])
    return points, intervals


def bytes_to_bin(x, points, intervals):
    v = decode_id(x).to(points.dtype).unsqueeze(-1)
    return torch.clamp((v - points + intervals) / intervals, 0, 1)


def leaky(x):
    return F.leaky_relu(x, 0.1)


class Dense(nn.Linear):
    """nn.Linear whose weight is stored transposed like flax (kernel: in x out)."""
    def __init__(self, i, o, bias=False):
        super().__init__(i, o, bias=bias)


class MLP(nn.Module):
    def __init__(self, i, features, last_lin=True, bias=False):
        super().__init__()
        self.layers = nn.ModuleList(); self.last_lin = last_lin
        for c in features:
            self.layers.append(Dense(i, c, bias)); i = c

    def forward(self, x):
        n = len(self.layers)
        for k, l in enumerate(self.layers):
            x = l(x)
            if k < n - 1 or not self.last_lin:
                x = leaky(x)
        return x


class GLUMlp(nn.Module):
    def __init__(self, i, inter, out=None):
        super().__init__()
        self.gate = Dense(i, inter); self.up = Dense(i, inter); self.down = Dense(inter, out or i)

    def forward(self, x):
        return self.down(F.silu(self.gate(x)) * self.up(x))


class RMSNorm(nn.Module):
    def __init__(self, c, eps=1e-6):
        super().__init__(); self.scale = nn.Parameter(torch.ones(c)); self.eps = eps

    def forward(self, x):
        return x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * self.scale


def rope_cos_sin(head_dim, max_len, theta=10000.0):
    freqs = 1.0 / (theta ** (torch.arange(0, head_dim, 2, dtype=torch.float32)[: head_dim // 2] / head_dim))
    t = torch.arange(max_len, dtype=torch.float32)
    f = torch.outer(t, freqs); f = torch.cat([f, f], -1)
    return f.cos(), f.sin()


def rotate_half(x):
    h = x.shape[-1] // 2
    return torch.cat([-x[..., h:], x[..., :h]], -1)


class MHA(nn.Module):
    def __init__(self, c, heads, rope=False, max_len=None):
        super().__init__()
        self.h = heads; self.d = c // heads; self.rope = rope
        self.query = Dense(c, c); self.key = Dense(c, c); self.value = Dense(c, c); self.out = Dense(c, c)
        if rope:
            cos, sin = rope_cos_sin(self.d, max_len)
            self.register_buffer('cos', cos, persistent=False); self.register_buffer('sin', sin, persistent=False)

    def forward(self, x, key_padding_mask=None):
        B, L, C = x.shape
        q = self.query(x).view(B, L, self.h, self.d); k = self.key(x).view(B, L, self.h, self.d); v = self.value(x).view(B, L, self.h, self.d)
        if self.rope:
            cos = self.cos[:L][None, :, None, :]; sin = self.sin[:L][None, :, None, :]
            q = q * cos + rotate_half(q) * sin; k = k * cos + rotate_half(k) * sin
        q = q / math.sqrt(self.d)
        w = torch.einsum('bqhd,bkhd->bhqk', q, k)
        if key_padding_mask is not None:
            w = w.masked_fill(key_padding_mask[:, None, None, :], torch.finfo(w.dtype).min)
        w = torch.softmax(w, -1)
        o = torch.einsum('bhqk,bkhd->bqhd', w, v).reshape(B, L, C)
        return self.out(o)


class LlamaEncoderLayer(nn.Module):
    def __init__(self, c, heads, rope=False, max_len=None):
        super().__init__()
        self.ln_1 = RMSNorm(c); self.attn = MHA(c, heads, rope, max_len); self.ln_2 = RMSNorm(c); self.mlp = GLUMlp(c, 2 * c)

    def forward(self, x, mask=None, a_s=None, a_b=None, o_s=None, o_b=None):
        y = self.attn(self.ln_1(x), mask)
        if a_s is not None: y = y * a_s
        if a_b is not None: y = y + a_b
        x = x + y
        z = self.mlp(self.ln_2(x))
        if o_s is not None: z = z * o_s
        if o_b is not None: z = z + o_b
        return x + z


class LayerNorm(nn.LayerNorm):
    def __init__(self, c):
        super().__init__(c, eps=1e-6)


class CardEncoder(nn.Module):
    def __init__(self, c):
        super().__init__()
        e = lambda n, d: SafeEmbedding(n, d)
        self.num_fc = MLP(32, (c // 8,), last_lin=False)
        self.owner = e(2, c // 16); self.position = e(9, c // 16); self.overlay = e(2, c // 16); self.attribute = e(8, c // 16)
        self.race = e(27, c // 16); self.level = e(14, c // 16); self.counter = e(16, c // 16); self.negated = e(3, c // 16)
        self.atk = Dense(c // 8, c // 16); self.def_ = Dense(c // 8, c // 16); self.type_ = Dense(25, c // 16 * 2)
        self.id_mlp = MLP(1024, (c,)); self.loc = e(9, c // 16 * 2); self.seq = e(76, c // 16 * 2)
        self.mlp = MLP(c // 16 * 2 * 3 + c // 16 * 10, (c,)); self.ln = LayerNorm(c)
        p, i = make_bin_params(); self.register_buffer('bp', p, persistent=False); self.register_buffer('bi', i, persistent=False)

    def num(self, x):
        return self.num_fc(bytes_to_bin(x, self.bp, self.bi))

    def forward(self, x_id, x, mask):
        x1 = x[:, :, :10].long(); x2 = x[:, :, 10:].float()
        x_loc = x1[:, :, 0]; x_seq = x1[:, :, 1]
        x_atk = self.atk(self.num(x2[:, :, 0:2])); x_def = self.def_(self.num(x2[:, :, 2:4]))
        x_type = self.type_(x2[:, :, 4:])
        x_id = F.silu(self.id_mlp(x_id))
        feats = [x_id, self.loc(x_loc), self.seq(x_seq), self.owner(x1[:, :, 2]), self.position(x1[:, :, 3]), self.overlay(x1[:, :, 4]),
                 self.attribute(x1[:, :, 5]), self.race(x1[:, :, 6]), self.level(x1[:, :, 7]), self.counter(x1[:, :, 8]),
                 self.negated(x1[:, :, 9]), x_atk, x_def, x_type]
        if mask is not None:
            feats = [torch.where(mask[..., i:i + 1] == 1, f, f[..., -1:, :]) for i, f in enumerate(feats)]
        x_cards = self.mlp(torch.cat(feats[1:], -1)) * feats[0]
        return self.ln(x_cards)


class GlobalEncoder(nn.Module):
    def __init__(self, c):
        super().__init__()
        self.count = SafeEmbedding(100, c // 16); self.hand_count = SafeEmbedding(100, c // 16)
        self.num_fc = MLP(32, (c // 8,), last_lin=False)
        self.lp = Dense(c // 8, c // 4); self.oppo_lp = Dense(c // 8, c // 4)
        self.turn = SafeEmbedding(20, c // 8); self.phase = SafeEmbedding(11, c // 8); self.if_first = SafeEmbedding(2, c // 8); self.is_my_turn = SafeEmbedding(2, c // 8)
        self.ln = LayerNorm(c // 4 * 2 + c // 8 * 4 + c // 16 * 14 + c // 16 * 2)
        p, i = make_bin_params(); self.register_buffer('bp', p, persistent=False); self.register_buffer('bi', i, persistent=False)

    def forward(self, x):
        B = x.shape[0]
        x1 = x[:, :4].float(); x2 = x[:, 4:8].long(); x3 = x[:, 8:22].long()
        nb = lambda v: self.num_fc(bytes_to_bin(v, self.bp, self.bi))
        f = torch.cat([self.lp(nb(x1[:, 0:2])), self.oppo_lp(nb(x1[:, 2:4])), self.turn(x2[:, 0]), self.phase(x2[:, 1]), self.if_first(x2[:, 2]),
                       self.is_my_turn(x2[:, 3]), self.count(x3).reshape(B, -1), self.hand_count(x3[:, 1]), self.hand_count(x3[:, 8])], -1)
        return self.ln(f)


class ActionEncoderV1(nn.Module):
    def __init__(self, c):
        super().__init__(); d = 8
        self.msg = SafeEmbedding(30, c // d); self.act = SafeEmbedding(10, c // d); self.finish = SafeEmbedding(3, c // d // 2)
        self.effect = SafeEmbedding(256, c // d * 2); self.phase = SafeEmbedding(4, c // d // 2); self.position = SafeEmbedding(9, c // d)
        self.number = SafeEmbedding(13, c // d // 2); self.place = SafeEmbedding(31, c // d); self.attrib = SafeEmbedding(10, c // d // 2)
        self.out_dim = c // d * 4 + c // d * 2 + c // d // 2 * 4

    def forward(self, x):
        return [self.msg(x[..., 0]), self.act(x[..., 1]), self.finish(x[..., 2]), self.effect(x[..., 3]), self.phase(x[..., 4]),
                self.position(x[..., 5]), self.number(x[..., 6]), self.place(x[..., 7]), self.attrib(x[..., 8])]


class Encoder(nn.Module):
    def __init__(self, c=128, num_layers=2, n_embed=999, embed_dim=1024):
        super().__init__()
        self.c = c; heads = max(2, c // 128)
        self.id_embed = SafeEmbedding(n_embed + 1, embed_dim)
        self.card_encoder = CardEncoder(c)
        self.action_encoder = ActionEncoderV1(c)
        self.g_card_embed = nn.Parameter(torch.zeros(1, c))
        self.card_layers = nn.ModuleList([LlamaEncoderLayer(c, heads) for _ in range(num_layers)])
        self.card_ln = LayerNorm(c)
        self.global_encoder = GlobalEncoder(c)
        self.global_fc = Dense(self.global_encoder.ln.normalized_shape[0], c)
        self.global_ln1 = LayerNorm(c); self.global_glu = GLUMlp(c, c * 2); self.global_ln2 = LayerNorm(c)
        self.h_id_fc = Dense(embed_dim, c)
        self.h_turn = SafeEmbedding(20, c // 2); self.h_phase = SafeEmbedding(12, c // 2)
        self.h_ln = LayerNorm(self.action_encoder.out_dim + c + c); self.h_fc = Dense(self.action_encoder.out_dim + c + c, c)
        self.h_layer = LlamaEncoderLayer(c, heads, rope=True, max_len=64); self.h_ln2 = LayerNorm(c)
        self.na_card_embed = nn.Parameter(torch.zeros(1, c))
        self.a_id_fc = Dense(embed_dim, c)
        self.a_ln = LayerNorm(self.action_encoder.out_dim + c); self.a_fc = Dense(self.action_encoder.out_dim + c, c)
        self.a_card_fc = Dense(c, c); self.a_out_fc = Dense(c, c); self.a_g_fc = Dense(c, c)
        self.state_glu = GLUMlp(4 * c, c * 2, c); self.state_ln = LayerNorm(c)

    def embed_id(self, x):
        return self.id_embed(torch.clamp(decode_id(x), max=self.id_embed.num_embeddings - 1))

    def forward(self, obs):
        x_cards, x_global, x_actions, x_h = obs['cards_'], obs['global_'], obs['actions_'], obs['h_actions_']
        mask = obs.get('mask_', None)
        B = x_global.shape[0]; c = self.c
        valid = x_global[:, -1] == 0
        f_cards = self.card_encoder(self.embed_id(x_cards[:, :, :2]), x_cards[:, :, 2:], mask)
        f = torch.cat([self.g_card_embed.expand(B, 1, c), f_cards], 1)
        for l in self.card_layers:
            f = l(f, None)
        f = self.card_ln(f); f_g_card = f[:, 0]
        xg = self.global_fc(self.global_encoder(x_global))
        f_global = self.global_ln2(xg + self.global_glu(self.global_ln1(xg)))
        xh = x_h.long()
        h_mask = xh[:, :, 3] == 0
        h_mask = torch.cat([torch.zeros_like(h_mask[:, :1]), h_mask[:, 1:]], 1)
        hf = self.action_encoder(xh[:, :, 3:12]) + [self.h_id_fc(self.embed_id(xh[..., 1:3])), self.h_turn(xh[:, :, 12]), self.h_phase(xh[:, :, 13])]
        hf = self.h_fc(self.h_ln(torch.cat(hf, -1)))
        f_g_h = self.h_ln2(self.h_layer(hf, h_mask)[:, 0])
        # only as many option slots as the longest decision in this batch (the cap is 128, most decisions have under 30):
        # padded slots are masked anyway, so this changes no result, only the work done
        na = int((x_actions[:, :, 3] != 0).sum(1).max().clamp(min=1))
        na = min(x_actions.shape[1], next((b for b in (16, 24, 32, 48, 64, 96) if b >= na), 128))   # few distinct sizes keep GPU kernels cached
        xa = x_actions[:, :na].long()
        f_cards2 = torch.cat([self.na_card_embed.expand(B, 1, c), f[:, 1:]], 1)
        f_a_cards = f_cards2[torch.arange(B, device=xa.device)[:, None], xa[..., 0]]
        af = self.action_encoder(xa[..., 3:]) + [self.a_id_fc(self.embed_id(xa[..., 1:3]))]
        af = self.a_fc(self.a_ln(torch.cat(af, -1)))
        f_actions = af + self.a_out_fc(F.silu(self.a_card_fc(f_a_cards)) * af)
        a_mask = xa[:, :, 3] == 0
        a_mask = torch.cat([torch.zeros_like(a_mask[:, :1]), a_mask[:, 1:]], 1)
        keep = (~a_mask).to(f_actions.dtype)
        f_g_actions = (self.a_g_fc(f_actions) * keep[:, :, None]).sum(1) / keep.sum(1, keepdim=True)
        f_state = self.state_ln(self.state_glu(torch.cat([f_g_card, f_global, f_g_h, f_g_actions], -1)))
        return f_actions, f_state, a_mask, valid


class LSTMCell(nn.Module):
    """flax OptimizedLSTMCell: input kernels without bias, hidden kernels with bias; carry = (c, h)."""
    def __init__(self, i, h):
        super().__init__()
        self.ii = Dense(i, h); self.if_ = Dense(i, h); self.ig = Dense(i, h); self.io = Dense(i, h)
        self.hi = Dense(h, h, True); self.hf = Dense(h, h, True); self.hg = Dense(h, h, True); self.ho = Dense(h, h, True)

    def forward(self, carry, x):
        c, h = carry
        i = torch.sigmoid(self.ii(x) + self.hi(h)); f = torch.sigmoid(self.if_(x) + self.hf(h))
        g = torch.tanh(self.ig(x) + self.hg(h)); o = torch.sigmoid(self.io(x) + self.ho(h))
        c = f * c + i * g; h = o * torch.tanh(c)
        return (c, h), h

    # Same maths with the four gates fused into one matrix (order i, f, o, g) - far fewer GPU kernel launches.
    def fused_weights(self):
        wx = torch.cat([self.ii.weight, self.if_.weight, self.io.weight, self.ig.weight], 0)
        wh = torch.cat([self.hi.weight, self.hf.weight, self.ho.weight, self.hg.weight], 0)
        bh = torch.cat([self.hi.bias, self.hf.bias, self.ho.bias, self.hg.bias], 0)
        return wx, wh, bh

    @staticmethod
    def fused_step(c, h, xproj, wh, bh):
        H = c.shape[-1]
        gates = torch.addmm(bh, h, wh.t()) + xproj
        ifo = torch.sigmoid(gates[:, :3 * H]); g = torch.tanh(gates[:, 3 * H:])
        i, f, o = ifo[:, :H], ifo[:, H:2 * H], ifo[:, 2 * H:]
        c = torch.addcmul(f * c, i, g)
        h = o * torch.tanh(c)
        return c, h


class FiLMActor(nn.Module):
    def __init__(self, c, rnn_c):
        super().__init__()
        self.film = Dense(rnn_c, c * 4, True); self.layer = LlamaEncoderLayer(c, max(2, c // 128)); self.out = Dense(c, 1, True)

    def forward(self, f_state, f_actions, mask):
        a_s, a_b, o_s, o_b = torch.chunk(self.film(f_state)[:, None, :], 4, -1)
        logits = self.out(self.layer(f_actions, mask, a_s, a_b, o_s, o_b))[:, :, 0]
        return logits.masked_fill(mask, torch.finfo(logits.dtype).min)


class Critic(nn.Module):
    def __init__(self, i, width=128, depth=3):
        super().__init__(); self.mlp = MLP(i, (width,) * depth, last_lin=False); self.out = Dense(width, 1, True)

    def forward(self, x):
        return self.out(self.mlp(x))


class RNNAgent(nn.Module):
    def __init__(self, c=128, num_layers=2, rnn_c=512, n_embed=999):
        super().__init__()
        self.rnn_c = rnn_c
        self.encoder = Encoder(c, num_layers, n_embed)
        self.lstm = LSTMCell(c, rnn_c)
        self.actor = FiLMActor(c, rnn_c)
        self.critic = Critic(rnn_c)

    def init_rnn_state(self, n, device='cpu'):
        z = torch.zeros(n, self.rnn_c, device=device)
        return (z, z.clone())

    @staticmethod
    def select(main, a, b):  # per-row choose a where main else b, for (c, h) tuples
        m = main[:, None]
        return tuple(torch.where(m, x, y) for x, y in zip(a, b))

    def step(self, obs, rstate1, rstate2, main, done=None):
        """One decision per env. rstate1 = memory of the 'main' player, rstate2 = the other player's; main[i] = whose turn.
        Returns new (rstate1, rstate2), logits, value, valid — same as flax rnn_step_by_main."""
        f_actions, f_state, mask, valid = self.encoder(obs)
        rs = self.select(main, rstate1, rstate2)
        rs, h = self.lstm(rs, f_state)
        r1 = self.select(main, rs, rstate1); r2 = self.select(main, rstate2, rs)
        if done is not None:
            d = done[:, None]
            r1 = tuple(torch.where(d, torch.zeros_like(x), x) for x in r1); r2 = tuple(torch.where(d, torch.zeros_like(x), x) for x in r2)
        return (r1, r2), self.actor(h, f_actions, mask), self.critic(h), valid

    def unroll(self, obs, rstate1, rstate2, dones, mains):
        """T steps x B envs (obs leaves shaped (T*B, ...)), memory carried like flax rnn_forward_2p. Returns logits/values for all steps."""
        f_actions, f_state, mask, valid = self.encoder(obs)
        TB = f_state.shape[0]; B = rstate1[0].shape[0]; T = TB // B
        wx, wh, bh = self.lstm.fused_weights()
        xp = (f_state @ wx.t()).view(T, B, -1)            # input part of all gates, all steps, one matmul
        M = mains.view(T, B, 1); K = (~dones).view(T, B, 1).to(f_state.dtype)   # K = keep memory (0 where done)
        H = rstate1[0].shape[-1]
        r1 = torch.cat(rstate1, -1); r2 = torch.cat(rstate2, -1)   # memory as [c | h]
        outs = []
        for t in range(T):
            m = M[t]
            rs = torch.where(m, r1, r2)
            c, h = self.lstm.fused_step(rs[:, :H], rs[:, H:], xp[t], wh, bh); outs.append(h)
            new = torch.cat([c, h], -1)
            r1 = torch.where(m, new, r1) * K[t]; r2 = torch.where(m, r2, new) * K[t]
        h = torch.stack(outs).view(TB, -1)
        return ((r1[:, :H], r1[:, H:]), (r2[:, :H], r2[:, H:])), self.actor(h, f_actions, mask), self.critic(h), valid
