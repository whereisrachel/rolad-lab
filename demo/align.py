# Replay the old lab's engine-tested turn-1 lines inside the AI's engine (ygoenv).
# Phase 1 (this file): find, for each lab line, the ygoenv action sequence that reproduces it.
# Output per line: seed, forced deck order, action list, which decisions came from the lab line, how far it got.
import os, sys, json, glob, re, sqlite3, time, argparse, collections
import numpy as np
sys.path.insert(0, os.environ.get('YGOAI_PORT', '/tmp/port/ygoai_torch'))
import ygoenv
from ygoenv.ygopro import ygopro_ygoenv as YCORE
from ygoai.utils import init_ygopro

p = argparse.ArgumentParser()
p.add_argument('--lines', default='/tmp/lib/in')
p.add_argument('--run', default='/tmp/h2hrun')
p.add_argument('--deck', default='final-br')
p.add_argument('--opp', default='o_typhoon')
p.add_argument('--edo-cdb', default='/tmp/rl-git/vendor/cdb/cards.cdb')
p.add_argument('--ygo-cdb', default='/tmp/ext/ygo-agent/assets/locale/en/cards.cdb')
p.add_argument('--start', type=int, default=0)
p.add_argument('--n', type=int, default=200)
p.add_argument('--stride', type=int, default=1)
p.add_argument('--max-skip', type=int, default=3)
p.add_argument('--max-replays', type=int, default=200)
p.add_argument('--out', default='/tmp/demo/aligned.jsonl')
p.add_argument('--debug', type=int, default=0)
a, _unknown = p.parse_known_args()
a.run, a.lines, a.edo_cdb, a.ygo_cdb, a.out = (os.path.abspath(x) for x in (a.run, a.lines, a.edo_cdb, a.ygo_cdb, a.out))

os.chdir(a.run)
init_ygopro('YGOPro-v1', 'english', os.path.join(a.run, 'decks'), os.path.join(a.run, 'code_list_ours.txt'))
CODES = [int(l.split()[0]) for l in open(os.path.join(a.run, 'code_list_ours.txt'))]
CID2CODE = {i + 1: c for i, c in enumerate(CODES)}
deck_main = []
for l in open(os.path.join(a.run, 'decks', a.deck + '.ydk')):
    l = l.strip()
    if l.startswith('#extra'): break
    if l.isdigit(): deck_main.append(int(l))

YGO_CDB = a.ygo_cdb
CDBS = [YGO_CDB, a.edo_cdb, a.edo_cdb.replace('cards.cdb', 'cards-unofficial.cdb')]
ALIAS = {}; NAME2CODES = collections.defaultdict(set); STRS = collections.defaultdict(list)
for path in CDBS:
    if not os.path.exists(path): continue
    db = sqlite3.connect(path)
    for i, al in db.execute('select id, alias from datas'): ALIAS.setdefault(i, al or i)
canon = lambda c: ALIAS.get(c) or c
for path in CDBS:
    if not os.path.exists(path): continue
    db = sqlite3.connect(path)
    for row in db.execute('select id, name, ' + ', '.join(f'str{i}' for i in range(1, 17)) + ' from texts'):
        NAME2CODES[row[1]].add(canon(row[0])); STRS[row[0]].append(row[2:])
# names the lab's newer card database spells differently
for nm, c in {'Theorealize Medius': 90875418, 'Ars Magna - "Citrinitas"': 37279096, 'Ars Magna of Purification and Corruption': 62368221,
              'Medicurius the Power Patron of Illusions': 4063756, 'Ars Magna of Infinity and Finity': 36270527}.items():
    NAME2CODES[nm].add(c)
NAMES = sorted(NAME2CODES, key=len, reverse=True)
DECK_CANON = {canon(c) for c in deck_main} | {canon(c) for c in CODES}

def env_make():
    return ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=1, num_threads=1, seed=1, deck1=a.deck, deck2=a.opp,
                       max_options=128, n_history_actions=32, play_mode='self', async_reset=False, greedy_reward=False, timeout=600, oppo_info=False, player=-1)
ENV = env_make()

LOCS = {'Deck': (1, None), 'hand': (2, None), 'GY': (5, None), 'banishment': (6, None), 'Extra Deck': (7, None),
        'EMZ-L': (3, 5), 'EMZ-R': (3, 6), 'Field': (4, 5), 'FZ': (4, 5)}
for i in range(5):
    LOCS[f'M{i + 1}'] = (3, i); LOCS[f'S{i + 1}'] = (4, i)
IDLE_ACT = {0: 4, 1: 3, 2: 2, 3: 5, 4: 1, 5: 8}   # EDOPro idle action -> ygoenv act (summon, spsummon, repos, mset, sset, activate)
POS_ID = {1: 1, 2: 2, 4: 4, 8: 6}
PREFIX = re.compile(r'^(Activate|Link Summon|Special Summon \(procedure\)|Normal Summon|Tribute Summon|Set Spell/Trap|Set Monster|Set|Selected|select|Synchro Summon|Xyz Summon|Pendulum Summon|Change position of|Flip Summon) ')


def parse_card(text):
    """'Fiendsmith Engraver (hand): desc' -> (codes, loc, desc)"""
    t = PREFIX.sub('', text, count=1)
    m = re.match(r'^(.*) \(([^()]*)\)(?:: (.*))?$', t, re.S)
    name, loc, desc = (m.group(1), m.group(2), m.group(3)) if m else (t, None, None)
    codes = NAME2CODES.get(name)
    if not codes:   # unknown spelling: longest known name contained in the text
        for nm in NAMES:
            if nm in t: codes = NAME2CODES[nm]; break
    return codes or set(), loc, desc


def expand(rec):
    """lab steps -> atomic steps (auto/opponent steps dropped; multi-picks split)"""
    out = []
    for x in rec['raw']:
        if x['seat'] != 0: continue
        r = x['resp']; t = r['type']; lab = x.get('label', '')
        if x.get('auto'):
            out.append(dict(t=t, resp=r, label='(auto) ' + lab, opt=True)); continue
        if t in (5, 12, 14) and len(r.get('indicies') or []) > 1:
            parts = re.split(r', (?=[^,]*\()', re.sub(r'^Selected ', '', lab))
            for k, ix in enumerate(r['indicies']):
                out.append(dict(t=t, resp={'type': t, 'indicies': [ix]}, label='Selected ' + (parts[k] if k < len(parts) else ''), k=k))
            out.append(dict(t='fin', resp={}, label='(finish if asked)'))
        else:
            out.append(dict(t=t, resp=r, label=lab))
            if t in (5, 12, 14): out.append(dict(t='fin', resp={}, label='(finish if asked)'))
    return out


def options(o):
    cards = o['cards_'][0]; acts = o['actions_'][0]; res = []
    for r in acts:
        if r[3] == 0: break
        cid = (int(r[1]) << 8) | int(r[2]); spec = int(r[0])
        loc = seq = ctl = None
        if spec > 0:
            c = cards[spec - 1]; loc, seq, ctl = int(c[2]), int(c[3]), int(c[4])
        res.append(dict(code=canon(CID2CODE.get(cid, 0)) if cid else 0, loc=loc, seq=seq, ctl=ctl, msg=int(r[3]), act=int(r[4]), fin=int(r[5]),
                        eff=int(r[6]), phase=int(r[7]), pos=int(r[8]), num=int(r[9]), place=int(r[10]), attr=int(r[11])))
    return res


def card_ok(op, codes, loc):
    if codes and op['code'] not in codes: return False
    if loc in LOCS and op['loc'] is not None:
        L, S = LOCS[loc]
        if op['loc'] != L: return False
        if S is not None and op['seq'] != S + 1: return False   # obs sequence is 1-based on the field
    return True


def eff_ok(op, codes, desc):
    """match the effect description text to the card's string number when we can"""
    if not desc or op['act'] != 8: return True
    for c in codes:
        for code in [c] + [k for k, v in ALIAS.items() if v == c][:4]:
            for s in STRS.get(code, []):
                for n, txt in enumerate(s):
                    if txt and txt.strip() == desc.strip():
                        return op['eff'] == n + 2
    return True


def match(step, ops):
    """indices of the options that do what this lab step did (empty = no match)"""
    t = step['t']; r = step['resp']; msgs = {o['msg'] for o in ops}
    if t == 'fin':
        return [i for i, o in enumerate(ops) if o['fin']]
    if t == 1:
        if 1 not in msgs: return []
        act = r.get('action')
        if act == 6: return [i for i, o in enumerate(ops) if o['phase'] == 1]
        if act == 7: return [i for i, o in enumerate(ops) if o['phase'] == 3]
        codes, loc, desc = parse_card(step['label'])
        want = IDLE_ACT.get(act)
        c = [i for i, o in enumerate(ops) if o['act'] == want and card_ok(o, codes, loc)]
        ce = [i for i in c if eff_ok(ops[i], codes, desc)]
        return ce or c
    if t in (2, 3):
        if msgs & {6, 7}: return [0] if r.get('yes') else [len(ops) - 1]
        if 2 in msgs:   # EDOPro asks optional triggers one by one (yes/no); ygoenv offers them together as a chain choice
            if r.get('yes'): return [i for i, o in enumerate(ops) if o['act'] == 8]
            return [i for i, o in enumerate(ops) if o['act'] == 9]
        return []
    if t == 4:
        if 10 not in msgs: return []
        i = r.get('index', 0)
        return [i] if i < len(ops) else []
    if t == 8:
        if msgs & {6, 7} and 2 not in msgs:   # the reverse: EDOPro offered a chain, ygoenv asks yes/no for the one trigger
            if r.get('index') is None: return [len(ops) - 1]
            codes, loc, desc = parse_card(step['label'])
            return [0] if card_ok(ops[0], codes, loc) else []
        if 2 not in msgs: return []
        if r.get('index') is None: return [i for i, o in enumerate(ops) if o['act'] == 9]
        codes, loc, desc = parse_card(step['label']); i = r['index']
        if i < len(ops) and ops[i]['act'] == 8 and card_ok(ops[i], codes, loc): return [i]
        c = [j for j, o in enumerate(ops) if o['act'] == 8 and card_ok(o, codes, loc)]
        return [j for j in c if eff_ok(ops[j], codes, desc)] or c
    if t in (5, 12, 14, 7):
        want_msg = {5: {3, 9}, 12: {4, 3, 9}, 14: {12, 9, 3}, 7: {9, 3}}[t]
        if not msgs & want_msg: return []
        if t == 7 and r.get('index') is None: return [i for i, o in enumerate(ops) if o['fin']]
        codes, loc, _ = parse_card(re.sub(r' value .*$', '', step['label']))
        c = [i for i, o in enumerate(ops) if not o['fin'] and card_ok(o, codes, loc)]
        ix = r.get('index') if t == 7 else (r.get('indicies') or [None])[0]
        if ix is not None and ix in c: c = [ix] + [j for j in c if j != ix]
        return c
    if t == 10:
        if not msgs & {11, 13}: return []
        pl = r['places'][0]; base = {(0, 4): 1, (0, 8): 8, (1, 4): 16, (1, 8): 23}.get((pl['player'], pl['location']))
        if base is None: return []
        return [i for i, o in enumerate(ops) if o['place'] == base + pl['sequence']]
    if t == 11:
        if 5 not in msgs: return []
        return [i for i, o in enumerate(ops) if o['pos'] == POS_ID.get(r.get('position'), -1)]
    if t == 15:
        return []   # sorting is automatic in ygoenv: always skipped
    if t == 16:
        if 15 not in msgs and 14 not in msgs: return []
        races = r.get('races') or [0]
        return [i for i, o in enumerate(ops) if o['num'] and (1 << (o['num'] - 1)) == races[0]] or [i for i, o in enumerate(ops) if o['num'] == races[0]]
    if t == 17:
        if 14 not in msgs: return []
        att = (r.get('attributes') or [0])[0]
        return [i for i, o in enumerate(ops) if o['attr'] and (1 << (o['attr'] - 1)) == att]
    return []


def opp_default(ops):
    for i, o in enumerate(ops):
        if o['act'] == 9: return i
    if ops and ops[0]['msg'] in (6, 7): return len(ops) - 1
    return 0


SEED_CACHE = {}


NO_DRAWS = [0] * 24


def fresh(order, seed, fdraws=None):
    YCORE.set_forced_hand(0, order); YCORE.set_duel_seed(seed); YCORE.set_forced_draws(0, list(fdraws or NO_DRAWS))
    o, inf = ENV.reset(); YCORE.set_duel_seed(-1); YCORE.set_forced_hand(0, [])
    return o, inf


def hand_codes(o):
    return {canon(CID2CODE.get((int(r[0]) << 8) | int(r[1]), 0)) for r in o['cards_'][0] if r[2] == 2 and r[4] == 0}


def deck_codes(o):
    return {canon(CID2CODE.get((int(r[0]) << 8) | int(r[1]), 0)) for r in o['cards_'][0] if r[2] == 1 and r[4] == 0}


def from_hand(step):
    """card codes this lab step takes from the hand (None if it does not)"""
    lab = step['label']; r = step['resp']
    if step['t'] == 1 and r.get('action') in (0, 3, 4) or step['t'] in (1, 5, 7, 8, 12) and '(hand)' in lab:
        codes, loc, _ = parse_card(lab)
        if loc in (None, 'hand'): return codes
    return None


def first_seed(order):
    for s in range(1, 200):
        o, inf = fresh(order, s)
        if int(inf['to_play'][0]) == 0 and int(o['global_'][0][4]) == 1: return s
    return None


def hard(st):
    return not (st.get('opt') or st['t'] in (15, 'fin'))


def solve(rec):
    order = [canon(c) if canon(c) in DECK_CANON else c for c in rec['order']]
    order = [14558127 if c == 14558128 else c for c in order]
    steps = expand(rec); N = len(steps); n_hard = sum(hard(st) for st in steps)
    seed = first_seed(order)
    if seed is None: return dict(ok=False, why='no seed')
    best = None; replays = 0
    # node: actions so far, lab step per action (-1 opponent, -2 engine-only prompt), lab-step status before each action
    # (0 open, 1 done, 2 dropped), current status, forced draws (card per effect draw, 0 = not forced)
    stack = [([], [], [], [0] * N, list(NO_DRAWS))]
    while stack and replays < a.max_replays:
        acts, labs, hist, stt, fd = stack.pop(); replays += 1
        o, inf = fresh(order, seed, fd); done = False; draw_at = []
        for k, x in enumerate(acts):
            o, rw, te, tr, inf = ENV.step(np.array([x], np.int32)); done = bool(te[0] or tr[0])
            while len(draw_at) < YCORE.forced_draws_done(0): draw_at.append(k)
        acts, labs, hist, stt = list(acts), list(labs), list(hist), list(stt); end = 'turn over'
        last_act = None
        for l_ in labs:
            if l_ >= 0 and steps[l_]['label'].startswith('Activate '):
                c_, loc_, _ = parse_card(steps[l_]['label']); last_act = (c_, loc_)

        def do(x, lab):
            nonlocal o, inf, done
            hist.append(list(stt)); acts.append(x); labs.append(lab)
            o, rw, te, tr, inf = ENV.step(np.array([x], np.int32)); done = bool(te[0] or tr[0])
            while len(draw_at) < YCORE.forced_draws_done(0): draw_at.append(len(acts) - 1)

        while not done and int(o['global_'][0][4]) == 1:
            ops = options(o); tp = int(inf['to_play'][0])
            if tp == 1:
                do(opp_default(ops), -1); continue
            open_hard = [j for j in range(N) if stt[j] == 0 and hard(steps[j])]
            if not open_hard: end = 'line done'; break
            # candidate lab steps: open steps from the first open one, up to and including the next main-phase action,
            # at most max_skip open hard steps passed over (the two engines sometimes ask in a different order)
            window = []; passed = 0; idle = any(o_['msg'] == 1 for o_ in ops)
            for j in range(N):
                if stt[j] != 0: continue
                window.append(j)
                if steps[j]['t'] == 1 and hard(steps[j]): break
                if hard(steps[j]) and steps[j]['t'] not in (2, 3) and not idle:   # at the main menu only a main-phase action can match
                    passed += 1
                    if passed > a.max_skip: break
            cands = [(j, i) for j in window for i in match(steps[j], ops)]
            if not cands:
                extra = [i for i, o_ in enumerate(ops) if o_['act'] == 9 and o_['msg'] == 2]   # a chain the lab never saw: pass
                same = len({(o_['code'], o_['loc'], o_['msg'], o_['act']) for o_ in ops}) == 1 and not ops[0]['fin']   # identical copies
                if extra or same:
                    do(extra[0] if extra else 0, -2); continue
                # 'Link Summon including this card': EDOPro pre-selects the card, ygoenv asks for it
                if last_act and any(o_['msg'] in (9, 3) for o_ in ops) and window and steps[window[0]]['t'] in (7, 'fin'):
                    inc = [i for i, o_ in enumerate(ops) if not o_['fin'] and card_ok(o_, last_act[0], last_act[1])]
                    if inc:
                        do(inc[0], -2); continue
                # a card the lab line uses from the hand is not in our hand: the lab drew it. Make an earlier draw take it.
                hc, dc = hand_codes(o), deck_codes(o); forced = False
                for j in window[:3]:
                    need = from_hand(steps[j])
                    if not need or need & hc: continue
                    x = sorted(need & dc)
                    if not x: continue
                    for d in range(len(draw_at)):   # pushed oldest first, so the latest draw is tried first
                        if fd[d] == 0:
                            nfd = list(fd); nfd[d] = x[0]; i = draw_at[d]
                            stack.append((acts[:i], labs[:i], hist[:i], list(hist[i]), nfd)); forced = True
                    if forced: break
                if not forced and draw_at:
                    for j in window[:3]:
                        codes, loc, _ = parse_card(steps[j]['label'])
                        if loc != 'Deck' or not codes or codes & dc or not codes & hc: continue
                        later = set()
                        for st in steps[j:]: later |= parse_card(st['label'])[0]
                        filler = sorted(dc - later - codes)
                        if not filler: continue
                        for d in range(len(draw_at)):
                            if fd[d] == 0:
                                nfd = list(fd); nfd[d] = filler[0]; i = draw_at[d]
                                stack.append((acts[:i], labs[:i], hist[:i], list(hist[i]), nfd)); forced = True
                        if forced: break
                if a.debug:
                    j0 = window[0] if window else 0
                    print('  no match at lab step', j0, steps[j0]['label'][:60], '| draws', len(draw_at), 'forced' if forced else '', '| window', [steps[j]['label'][:25] for j in window][:4], '| options:', [(o_['code'], o_['msg'], o_['act'], o_['loc'], o_['seq'], o_['place']) for o_ in ops][:6])
                end = 'no match: ' + (steps[window[0]]['label'][:90] if window else '?'); break
            seen = set(); uniq = []
            for j, i in cands:
                sig = (j, tuple(sorted((k, v) for k, v in ops[i].items() if k != 'seq' or ops[i]['loc'] in (3, 4))))
                if sig not in seen: seen.add(sig); uniq.append((j, i))
            def take(j, stt_):
                st2 = list(stt_); st2[j] = 1
                for k in range(j):   # earlier open steps the engine never asked for (it auto-answers one-choice prompts): dropped
                    if st2[k] == 0 and (steps[j]['t'] == 1 and hard(steps[j]) or not hard(steps[k]) or k < j - 3): st2[k] = 2
                return st2
            # an optional trigger the lab answered may not be the one ygoenv is asking about: also try declining it unmatched
            if any(o_['msg'] == 6 for o_ in ops) and ops[uniq[0][1]]['act'] != 9:
                stack.append((acts + [len(ops) - 1], labs + [-2], hist + [list(stt)], list(stt), list(fd)))
            for j, i in reversed(uniq[1:]):
                stack.append((acts + [i], labs + [j], hist + [list(stt)], take(j, stt), list(fd)))
            j, x = uniq[0]
            if a.debug > 1: print(f'    [{j}] {steps[j]["label"][:80]} -> opt {x} {ops[x]["code"]} msg{ops[x]["msg"]} act{ops[x]["act"]} (of {len(ops)}, {len(uniq)} cands)')
            st_new = take(j, stt); do(x, j); stt = st_new
            if steps[j]['label'].startswith('Activate '):
                c_, loc_, _ = parse_card(steps[j]['label']); last_act = (c_, loc_)
        got = sum(1 for j in range(N) if stt[j] == 1 and hard(steps[j]))
        last = max([j for j in range(N) if stt[j] == 1] or [-1])
        reach = sum(hard(st) for st in steps[:last + 1])
        score = (reach, got)
        if best is None or score > best['score']:
            best = dict(score=score, acts=acts, lab=labs, got=got, reach=reach, end=end, fd=[c for c in fd])
        if reach >= n_hard and got >= n_hard - 2: break
    n_dec = sum(1 for l in best['lab'] if l >= 0)
    fdl = best['fd']
    while fdl and fdl[-1] == 0: fdl = fdl[:-1]
    return dict(ok=best['reach'] >= n_hard, seed=seed, order=order, draws=fdl, acts=best['acts'], lab=best['lab'], got=best['got'], reach=best['reach'],
                n_hard=n_hard, n_dec=n_dec, end=best['end'], replays=replays)


def main():
    files = sorted(glob.glob(os.path.join(a.lines, '*.json')))[a.start::a.stride][:a.n]
    t0 = time.time(); stats = collections.Counter(); fracs = []
    with open(a.out, 'w') as fo:
        for k, f in enumerate(files):
            rec = json.load(open(f))
            if not rec['raw']: stats['empty'] += 1; continue
            try:
                res = solve(rec)
            except Exception as ex:
                res = dict(ok=False, why=repr(ex)[:200])
            res['file'] = os.path.basename(f); res['v'] = rec.get('v')
            fo.write(json.dumps(res) + '\n')
            stats['full' if res.get('ok') else 'partial'] += 1
            if 'reach' in res: fracs.append((res['reach'] / max(1, res['n_hard']), res['got'] / max(1, res['n_hard'])))
            if a.debug or k % 20 == 0:
                print(k, res['file'], 'ok' if res.get('ok') else 'PART', 'reach', res.get('reach'), 'got', res.get('got'), '/', res.get('n_hard'), 'dec', res.get('n_dec'), 'replays', res.get('replays'), res.get('end', res.get('why', '')), f'{time.time() - t0:.0f}s', flush=True)
    F = np.array(fracs) if fracs else np.zeros((1, 2))
    print('DONE', dict(stats), 'reached: mean', round(float(F[:, 0].mean()), 3), 'median', round(float(np.median(F[:, 0])), 3), '| matched: mean', round(float(F[:, 1].mean()), 3), f'{time.time() - t0:.0f}s')


if __name__ == '__main__':
    main()
