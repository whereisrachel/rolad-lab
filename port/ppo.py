# PPO pieces shared by train.py and the JAX-equivalence test. Ported from ygoai.rl.jax (truncated_gae_sep, clipped_surrogate_pg_loss)
# and cleanba.py (get_advantage_loss / compute_loss / compute_next_value) for the settings the ROLAD runs use.
import numpy as np
import torch
import torch.nn.functional as F


def gae_sep(next_v, values, rewards, next_dones, mains, gamma, lam, upgo):
    """numpy port of ygoai.rl.jax.truncated_gae_sep (two players, separate value chains). Inputs (T, B). Returns targets, advantages."""
    Tn = values.shape[0]
    z = np.zeros_like(next_v); o = np.ones(next_v.shape, bool)
    lg1, nv1, r1, du1, lr1, nq1 = z.copy(), next_v.copy(), z.copy(), o.copy(), next_v.copy(), next_v.copy()
    lg2, nv2, r2, du2, lr2, nq2 = z.copy(), -next_v, z.copy(), o.copy(), -next_v, -next_v
    adv = np.zeros_like(values); ret = np.zeros_like(values)
    for t in range(Tn - 1, -1, -1):
        cv, nd, rw, m1 = values[t], next_dones[t], rewards[t], mains[t]
        m2 = ~m1
        f = np.where(m1, 1.0, -1.0).astype(values.dtype)
        r1 = np.where(nd, rw * f, np.where(m1 & du1, 0, r1))
        r2 = np.where(nd, rw * -f, np.where(m2 & du2, 0, r2))
        rd1 = nd | ~du1; nv1 = np.where(rd1, 0, nv1); lg1 = np.where(rd1, 0, lg1)
        rd2 = nd | ~du2; nv2 = np.where(rd2, 0, nv2); lg2 = np.where(rd2, 0, lg2)
        du1 = np.where(nd, m1, np.where(m1 & ~du1, True, du1))
        du2 = np.where(nd, m2, np.where(m2 & ~du2, True, du2))
        lr1 = np.where(rd1, 0, lr1); lr2 = np.where(rd2, 0, lr2)
        lr1_ = r1 + gamma * np.where(nq1 >= nv1, lr1, nv1)
        lr2_ = r2 + gamma * np.where(nq2 >= nv2, lr2, nv2)
        ret[t] = np.where(m1, lr1_, lr2_)
        lr1 = np.where(m1, lr1_, lr1); lr2 = np.where(m2, lr2_, lr2)
        nq1 = np.where(m1, r1 + gamma * nv1, nq1); nq2 = np.where(m2, r2 + gamma * nv2, nq2)
        d1 = r1 + gamma * nv1 - cv; d2 = r2 + gamma * nv2 - cv
        lg1_ = d1 + gamma * lam * lg1; lg2_ = d2 + gamma * lam * lg2
        adv[t] = np.where(m1, lg1_, lg2_)
        nv1 = np.where(m1, cv, nv1); nv2 = np.where(m2, cv, nv2)
        lg1 = np.where(m1, lg1_, lg1); lg2 = np.where(m2, lg2_, lg2)
    targets = values + adv
    if upgo: adv = adv + ret - values
    return targets, adv



def ppo_loss(model, ob, ir1, ir2, d, mm, nobs, nm, acts, old_logp, rewards, next_dones, mains_np, T, B, cfg):
    """One minibatch: B whole games-in-progress x T moves (obs leaves (T*B, ...), time-major). Returns loss and parts."""
    (nr1, nr2), logits, values, _ = model.unroll(ob, ir1, ir2, d, mm)
    values = values[:, 0]
    with torch.no_grad():   # value after the batch from the side to move, signed for the 'main' player (cleanba compute_next_value)
        rs = model.select(nm, tuple(x.detach() for x in nr1), tuple(x.detach() for x in nr2))
        fa, fs, mask, _ = model.encoder(nobs)
        _, h = model.lstm(rs, fs)
        nv = model.critic(h)[:, 0]
        nv = torch.where(nm, nv, -nv)
    tg, adv = gae_sep(nv.float().cpu().numpy(), values.detach().float().cpu().numpy().reshape(T, B), rewards, next_dones, mains_np,
                      cfg['gamma'], cfg['gae_lambda'], cfg['upgo'])
    dev = values.device
    tg = torch.from_numpy(tg.reshape(-1)).to(dev); adv = torch.from_numpy(adv.reshape(-1)).to(dev)
    logp_all = F.log_softmax(logits.float(), -1)
    new_lp = logp_all.gather(1, acts[:, None])[:, 0]
    ratio = torch.exp(new_lp - old_logp)
    approx_kl = (ratio - 1) - torch.log(ratio)
    cr = ratio.clamp(1 - cfg['clip_coef'], 1 + cfg['clip_coef'])
    obj = torch.fmin(ratio * adv, cr * adv)
    if cfg['dual_clip_coef']:
        obj = torch.where(adv >= 0, obj, torch.fmax(obj, cfg['dual_clip_coef'] * adv))
    pg = -obj
    vl = 0.5 * (values - tg) ** 2
    if cfg['vloss_clip']: vl = torch.clamp(vl, max=cfg['vloss_clip'])
    ent = -(logp_all.exp() * logp_all).sum(-1)
    valid = (~d).float(); n = valid.sum().clamp(min=1)
    pg_l, v_l, e_l, kl = [(x * valid).sum() / n for x in (pg, vl, ent, approx_kl)]
    loss = pg_l - cfg['ent_coef'] * e_l + cfg['vf_coef'] * v_l
    return loss, (pg_l, v_l, e_l, kl)
