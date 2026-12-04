# Convert a YGO Agent flax checkpoint (.flax_model, msgpack) into the PyTorch RNNAgent in model.py, and back.
# Usage: python convert.py in.flax_model out.pt
import sys
import numpy as np
import torch
import msgpack


def _restore(b):
    # flax msgpack: numpy arrays are ext type 1 = (shape, dtype, buffer) packed with msgpack
    def ext_hook(code, data):
        if code == 1:
            shape, dtype, buf = msgpack.unpackb(data, raw=False)
            return np.frombuffer(buf, dtype=np.dtype(dtype)).reshape(shape)
        return msgpack.ExtType(code, data)
    return msgpack.unpackb(b, ext_hook=ext_hook, raw=False, strict_map_key=False)


def load_flax(path):
    return _restore(open(path, 'rb').read())


def mapping():
    """(torch name, flax path, kind) for every parameter. kind: dense (kernel -> weight.T), bias, embed, ln_scale, ln_bias, param,
    attn_in (kernel (C,h,d) -> (h*d, C)), attn_out (kernel (h,d,C) -> (C, h*d)), rms."""
    m = []
    def dense(t, f, bias=False):
        m.append((t + '.weight', f + '/kernel', 'dense'))
        if bias: m.append((t + '.bias', f + '/bias', 'bias'))
    def ln(t, f): m.append((t + '.weight', f + '/scale', 'vec')); m.append((t + '.bias', f + '/bias', 'vec'))
    def emb(t, f): m.append((t + '.weight', f + '/embedding', 'vec'))
    def llama(t, f):
        for k in ('query', 'key', 'value'): m.append((f'{t}.attn.{k}.weight', f'{f}/attn/{k}/kernel', 'attn_in'))
        m.append((f'{t}.attn.out.weight', f'{f}/attn/out/kernel', 'attn_out'))
        m.append((f'{t}.ln_1.scale', f'{f}/ln_1/scale', 'vec')); m.append((f'{t}.ln_2.scale', f'{f}/ln_2/scale', 'vec'))
        for k in ('gate', 'up', 'down'): dense(f'{t}.mlp.{k}', f'{f}/mlp/{k}')
    E = 'Encoder_0'; C = E + '/CardEncoder_0'; G = E + '/GlobalEncoder_0'; A = E + '/ActionEncoderV1_0'
    emb('encoder.id_embed', E + '/Embed_0')
    dense('encoder.card_encoder.num_fc.layers.0', C + '/MLP_0/Dense_0')
    for i, n in enumerate(['owner', 'position', 'overlay', 'attribute', 'race', 'level', 'counter', 'negated', 'loc', 'seq']):
        emb(f'encoder.card_encoder.{n}', f'{C}/Embed_{i}')
    dense('encoder.card_encoder.atk', C + '/Dense_0'); dense('encoder.card_encoder.def_', C + '/Dense_1'); dense('encoder.card_encoder.type_', C + '/Dense_2')
    dense('encoder.card_encoder.id_mlp.layers.0', C + '/MLP_1/Dense_0'); dense('encoder.card_encoder.mlp.layers.0', C + '/MLP_2/Dense_0')
    ln('encoder.card_encoder.ln', C + '/LayerNorm_0')
    for i, n in enumerate(['msg', 'act', 'finish', 'effect', 'phase', 'position', 'number', 'place', 'attrib']):
        emb(f'encoder.action_encoder.{n}', f'{A}/Embed_{i}')
    m.append(('encoder.g_card_embed', E + '/g_card_embed', 'vec')); m.append(('encoder.na_card_embed', E + '/na_card_embed', 'vec'))
    llama('encoder.card_layers.0', E + '/LlamaEncoderLayer_0'); llama('encoder.card_layers.1', E + '/LlamaEncoderLayer_1')
    llama('encoder.h_layer', E + '/LlamaEncoderLayer_2')
    ln('encoder.card_ln', E + '/LayerNorm_0'); ln('encoder.global_ln1', E + '/LayerNorm_1'); ln('encoder.global_ln2', E + '/LayerNorm_2')
    ln('encoder.h_ln', E + '/LayerNorm_3'); ln('encoder.h_ln2', E + '/LayerNorm_4'); ln('encoder.a_ln', E + '/LayerNorm_5'); ln('encoder.state_ln', E + '/LayerNorm_6')
    emb('encoder.global_encoder.count', G + '/Embed_0'); emb('encoder.global_encoder.hand_count', G + '/Embed_1')
    dense('encoder.global_encoder.num_fc.layers.0', G + '/MLP_0/Dense_0')
    dense('encoder.global_encoder.lp', G + '/Dense_0'); dense('encoder.global_encoder.oppo_lp', G + '/Dense_1')
    for i, n in enumerate(['turn', 'phase', 'if_first', 'is_my_turn']): emb(f'encoder.global_encoder.{n}', f'{G}/Embed_{i + 2}')
    ln('encoder.global_encoder.ln', G + '/LayerNorm_0')
    for i, n in enumerate(['global_fc', 'h_id_fc', 'h_fc', 'a_id_fc', 'a_fc', 'a_card_fc', 'a_out_fc', 'a_g_fc']): dense(f'encoder.{n}', f'{E}/Dense_{i}')
    emb('encoder.h_turn', E + '/Embed_1'); emb('encoder.h_phase', E + '/Embed_2')
    for k in ('gate', 'up', 'down'): dense(f'encoder.global_glu.{k}', f'{E}/GLUMlp_0/{k}'); dense(f'encoder.state_glu.{k}', f'{E}/GLUMlp_1/{k}')
    L = 'OptimizedLSTMCell_0'
    for k in ('ii', 'ig', 'io'): dense(f'lstm.{k}', f'{L}/{k}')
    dense('lstm.if_', L + '/if')
    for k in ('hi', 'hf', 'hg', 'ho'): dense(f'lstm.{k}', f'{L}/{k}', True)
    dense('actor.film', 'FiLMActor_0/Dense_0', True); dense('actor.out', 'FiLMActor_0/Dense_1', True); llama('actor.layer', 'FiLMActor_0/LlamaEncoderLayer_0')
    for i in range(3): dense(f'critic.mlp.layers.{i}', f'Critic_0/MLP_0/Dense_{i}')
    dense('critic.out', 'Critic_0/Dense_0', True)
    return m


def _get(tree, path):
    for k in path.split('/'): tree = tree[k]
    return np.asarray(tree)


def flax_to_torch(params):
    sd = {}
    for t, f, kind in mapping():
        a = _get(params, f).astype(np.float32)
        if kind == 'dense': a = a.T
        elif kind == 'attn_in': a = a.reshape(a.shape[0], -1).T
        elif kind == 'attn_out': a = a.reshape(-1, a.shape[-1]).T
        elif kind == 'bias' or kind == 'vec': a = a.reshape(a.shape)
        if t in ('encoder.g_card_embed', 'encoder.na_card_embed'): a = a.reshape(1, -1)
        sd[t] = torch.from_numpy(np.ascontiguousarray(a))
    return sd


def load_into(model, flax_path):
    d = load_flax(flax_path)
    sd = flax_to_torch(d['params'])
    missing, unexpected = model.load_state_dict(sd, strict=False)
    missing = [k for k in missing if not k.endswith(('cos', 'sin', 'bp', 'bi'))]
    assert not missing and not unexpected, (missing, unexpected)
    return model



def _ndarray_ext(a):
    a = np.ascontiguousarray(a)
    return msgpack.ExtType(1, msgpack.packb((list(a.shape), a.dtype.name, a.tobytes('C')), use_bin_type=True))


def torch_to_flax(sd, template_params):
    """Inverse of flax_to_torch: fill a copy of the template flax param tree with the torch weights."""
    import copy
    out = copy.deepcopy(template_params)
    def put(tree, path, val):
        ks = path.split('/')
        for k in ks[:-1]: tree = tree[k]
        tree[ks[-1]] = val
    for t, f, kind in mapping():
        a = sd[t].detach().float().cpu().numpy()
        shp = np.asarray(_get(template_params, f)).shape
        if kind in ('dense', 'attn_in', 'attn_out'): a = a.T
        put(out, f, np.ascontiguousarray(a.reshape(shp).astype(np.float32)))
    return out


def save_flax(model_or_sd, template_path, out_path):
    """Write a .flax_model (same msgpack layout flax.serialization.to_bytes uses) so cleanba/eval can load it."""
    sd = model_or_sd.state_dict() if hasattr(model_or_sd, 'state_dict') else model_or_sd
    tpl = load_flax(template_path)
    params = torch_to_flax(sd, tpl['params'])
    def enc(x):
        if isinstance(x, dict): return {k: enc(v) for k, v in x.items()}
        if isinstance(x, np.ndarray): return _ndarray_ext(x)
        return x
    b = msgpack.packb({'batch_stats': {}, 'params': enc(params)}, use_bin_type=True)
    tmp = out_path + '.tmp'
    with open(tmp, 'wb') as f: f.write(b)
    import os; os.replace(tmp, out_path)

if __name__ == '__main__':
    from model import RNNAgent
    m = load_into(RNNAgent(), sys.argv[1])
    torch.save(m.state_dict(), sys.argv[2]); print('saved', sys.argv[2])
