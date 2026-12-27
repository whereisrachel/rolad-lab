"""Isolated CPU rollouts and full-network terminal updates for the matched-deck experiment."""
import hashlib
import random
import numpy as np
import torch
import arena as a
import deck_matrix as dm

LIMIT=getattr(a,"FULL_EVAL_LIMIT",1000)
SAMPLE=12
TRAPS=(dm.ASH,dm.IMPERM,dm.VEILER)


def fresh(m,w,slot):
    args={"engine_limit":LIMIT} if hasattr(a,"FULL_EVAL_LIMIT") else {}
    return a.fresh(m,w,slot,**args)


def digest(h,obs,tp,act):
    for k in a.K:
        h.update(obs[k].tobytes())
    h.update(bytes((tp,act)))


def end_state(env,tp,seat,n):
    obs,r,end,tr,info=env.recv()
    dm.check(n<LIMIT and not tr[0] and abs(float(r[0]))==float(end[0])
             and a.core.engine_errors()==0,"invalid terminal or engine fault")
    outcome=(int((tp==seat)==(r[0]>0)),int(info["win_reason"][0])) if end[0] else None
    return obs,int(info["to_play"][0]),outcome


def replay(m,w,row,guard):
    dm.check(row["deal"]==a.fingerprint(w),"deal mismatch")
    env,obs,tp=fresh(m,w,"deck-replay")
    h=hashlib.sha256()
    actions=bytes.fromhex(row["actions"])
    dm.check(0<len(actions)<LIMIT,"bad length")
    for n,act in enumerate(actions,1):
        if n%32==1:
            guard()
        dm.check(act in a.legal(obs,tp==m.seat),"illegal replay")
        digest(h,obs,tp,act)
        env.send(np.array([act],np.int32))
        obs,tp,result=end_state(env,tp,m.seat,n)
        dm.check((result is not None)==(n==len(actions)),"length drift")
    dm.check(result==(row["win"],row["reason"]) and h.hexdigest()==row["digest"],"replay drift")


class Game:
    def __init__(self,m,w,i,slot,seed):
        self.m,self.w,self.i=m,w,i
        self.env,self.obs,self.tp=fresh(m,w,slot)
        self.acts=bytearray()
        self.hash=hashlib.sha256()
        self.mem={}
        self.result=None
        self.samples=[]
        self.seen=0
        self.rng=random.Random(seed+i)
        self.generator=torch.Generator().manual_seed(seed+i)
        hand=w[0][m.seat][:5]
        self.record=dict(foe=m.foe,seat=m.seat,i=i,deal=a.fingerprint(w),
                         enemy=a.fingerprint([w[0][1-m.seat],w[1]]),hand=list(hand),
                         access=bool(set(hand).intersection(TRAPS)),interruptions=0,board=None,
                         starter=None,plays={})

    def send(self,act):
        o=self.obs
        turn=int(o["global_"][0,4])
        if self.tp==self.m.seat:
            menu=o["actions_"][0]
            code=a.card(o,act)
            verb=int(menu[act,4])
            if turn==1 and self.m.seat==1 and verb==8 and code in TRAPS:
                self.record["interruptions"]+=1
            if verb in (3,4,8) and code in (*TRAPS,dm.DROPLET,dm.GOLEM):
                self.record["plays"][str(code)]=1
            if turn==1+self.m.seat and int(menu[act,3])==1 and self.record["board"] is None:
                self.record["board"]=len({int(c[3]) for c in o["cards_"][0] if c[4]==1 and c[2]==3})
                self.record["starter"]=any(menu[j,4] in (3,4,8) for j in a.legal(o))
        digest(self.hash,o,self.tp,act)
        self.acts.append(act)
        self.record["turn"]=turn
        self.env.send(np.array([act],np.int32))

    def receive(self):
        self.obs,self.tp,self.result=end_state(self.env,self.tp,self.m.seat,len(self.acts))
        if self.result is not None:
            self.record.update(win=self.result[0],reason=self.result[1],digest=self.hash.hexdigest(),
                               actions=self.acts.hex(),decisions=self.seen)


@torch.no_grad()
def forward(net,group,obs,key):
    zero=net.init_rnn_state(1,torch.device("cpu"))
    prior=tuple(torch.cat([g.mem.get(key,zero)[j] for g in group]) for j in range(2))
    fa,fs,mask,valid=net.encoder(obs)
    nxt,h=net.lstm(prior,fs)
    logits=net.actor(h,fa,mask)
    v=net.critic(h).flatten()
    dm.check(valid.all() and torch.isfinite(v).all(),"bad prediction")
    for j,g in enumerate(group):
        g.mem[key]=tuple(x[j:j+1].clone() for x in nxt)
    return logits,v,prior


def play(jobs,player,rivals,train,seed,guard,observers=None):
    games=[Game(m,w,i,k,seed) for k,(m,w,i) in enumerate(jobs)]
    if observers is not None:
        dm.check(len(observers)==len(games) and not train,"evaluation only")
        callbacks=dict(zip(games,observers,strict=True))
    while True:
        active=[g for g in games if g.result is None]
        if not active:
            break
        guard()
        for own in (False,True):
            group=[g for g in active if (g.tp==g.m.seat)==own]
            if not group:
                continue
            obs={k:torch.from_numpy(np.concatenate([g.obs[k] for g in group])) for k in a.K}
            if own:
                scores,values,prior=forward(player,group,obs,"player")
            else:
                scores=sum(forward(net,group,obs,i)[0] for i,net in enumerate(rivals))/len(rivals)
            for j,g in enumerate(group):
                choices=a.legal(g.obs,own)
                z=scores[j,choices]
                dm.check(torch.isfinite(z).all(),"invalid scores")
                sample=own and len(choices)>1 and int(g.obs["actions_"][0,0,3]) not in (11,13)
                act=choices[int(z.argmax())]
                if sample:
                    g.seen+=1
                    if train:
                        lp=(z/.82).log_softmax(0)
                        k=int(torch.multinomial(lp.exp(),1,generator=g.generator))
                        act=choices[k]
                        # Uniform reservoir over eligible decisions, including early responses.
                        idx=g.seen-1 if g.seen<=SAMPLE else g.rng.randrange(g.seen)
                        if idx<SAMPLE:
                            blocked=torch.ones(128,dtype=torch.bool)
                            blocked[choices]=False
                            item=(*(obs[name][j].clone() for name in a.K),
                                  *(x[j].clone() for x in prior),blocked,act,float(lp[k]),float(values[j]))
                            if idx==len(g.samples):
                                g.samples.append(item)
                            else:
                                g.samples[idx]=item
                if own and observers is not None:
                    rank=[choices[t] for t in z.argsort(descending=True,stable=True).tolist()]
                    act=callbacks[g](g.obs,rank,len(g.acts))
                    dm.check(act in choices,"invalid probe decision")
                g.send(act)
        for g in active:
            g.receive()
    # No gradients and no results before a separate native replay.
    for g in games:
        replay(g.m,g.w,g.record,guard)
    return games


def update(net,opt,games,seed,guard):
    data=[(*s,2*g.record["win"]-1) for g in games for s in g.samples]
    dm.check(len(data)>=8,"insufficient training choices")
    random.Random(seed).shuffle(data)
    losses=[]
    # Eight optimizer steps per batch for every list, independent of duel length.
    for j in range(8):
        guard()
        rows=list(zip(*data[j::8],strict=True))
        obs={k:torch.stack(col) for k,col in zip(a.K,rows[:4],strict=True)}
        c,h,blocked=map(torch.stack,rows[4:7])
        act,old,prior,target=map(torch.tensor,rows[7:])
        fa,fs,mask,valid=net.encoder(obs)
        _,state=net.lstm((c,h),fs)
        logits=net.actor(state,fa,mask)
        values=net.critic(state).flatten()
        logp=(logits/.82).masked_fill(blocked[:,:logits.size(1)],-1e9).log_softmax(1)
        ratio=(logp.gather(1,act[:,None]).flatten()-old).clamp(-6,6).exp()
        adv=(target-prior).clamp(-2,2)
        gain=torch.minimum(adv*ratio,adv*ratio.clamp(.85,1.15))
        loss=(-gain+.25*(values-target).square()).mean()
        dm.check(valid.all() and torch.isfinite(loss),"bad loss")
        opt.zero_grad(set_to_none=True)
        loss.backward()
        dm.check(all(p.grad is not None for p in net.parameters()),"missing gradient")
        torch.nn.utils.clip_grad_norm_(net.parameters(),.7,error_if_nonfinite=True)
        opt.step()
        losses.append(float(loss.detach()))
    return dict(samples=len(data),steps=len(losses),loss=sum(losses)/len(losses))
