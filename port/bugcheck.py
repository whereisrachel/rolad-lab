# ROLAD AI bug check (Dec 6). Runs every 3 hours in the cloud (full) and on the PC (quick); prints one PASS/FAIL line.
# What it catches:
#   fingerprint - fixed lab lines and seeded random games replayed; a hash of everything the AI sees must equal the goldens
#                 (made on the verified Linux engine). Any engine/observation change, or the PC's engine differing from the
#                 cloud's, shows up here. Every replayed move must also still be legal (no drift).
#   inputs      - (full mode, Linux) every option's card in the AI's features vs the card named in the engine's own menu text;
#                 training and verbose engines give identical observations; nothing over the option cap; card ids in range;
#                 no card-selection option without a card (spec lookup fallback).
#   hidden      - the opponent's hidden cards carry no id; the AI's own Deck rows are sorted (deck order not visible).
#   data        - recorded examples (planner/demo shards): move legal, memory finite, made with the current engine.
#   model       - weights finite; values and move probabilities finite and in range on real positions.
#   trainlog    - (PC) training numbers: no NaN, speed, KL, entropy, value loss in normal ranges, log fresh.
import os, sys, json, glob, time, hashlib, argparse, re, collections
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
p = argparse.ArgumentParser()
p.add_argument('--run', required=True, help='run folder with decks/, script/ and code_list_ours.txt')
p.add_argument('--mode', choices=['quick', 'full'], default='quick')
p.add_argument('--goldens', default=os.path.join(HERE, 'bugcheck_goldens.json'))
p.add_argument('--lines', default=os.path.join(HERE, 'bugcheck_lines.jsonl'))
p.add_argument('--write-goldens', action='store_true')
p.add_argument('--model', default='')
p.add_argument('--shards', nargs='*', default=[])
p.add_argument('--train-log', default='')
p.add_argument('--audit-games', type=int, default=60)
p.add_argument('--report', default='')
p.add_argument('--who', default='')
p.add_argument('--hub', action='store_true', help='post the result line to the hub log (PC: data\\hub.json via hubsync)')
a = p.parse_args()

RUN = os.path.abspath(a.run)
sys.path.insert(0, HERE)
results = collections.OrderedDict(); notes = []


def res(name, ok, detail):
    results[name] = dict(ok=bool(ok), detail=detail)


import ygoenv
from ygoenv.ygopro import ygopro_ygoenv as YCORE
from ygoai.utils import init_ygopro
os.chdir(RUN)
init_ygopro('YGOPro-v1', 'english', os.path.join(RUN, 'decks'), os.path.join(RUN, 'code_list_ours.txt'))
CODES = [int(l.split()[0]) for l in open(os.path.join(RUN, 'code_list_ours.txt'))]
CID2CODE = {i + 1: c for i, c in enumerate(CODES)}
K = ('cards_', 'global_', 'actions_', 'h_actions_')
MAXOPT = int(os.environ.get("BC_MAXOPT", 128))
DECKS = sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(RUN, 'decks', '*.ydk')))
OPPS = []; _seen = set()   # the deck folder may hold copies of a deck to weight how often it is drawn; check each list once
for _d in DECKS:
    _b = open(os.path.join(RUN, 'decks', _d + '.ydk'), 'rb').read().split(b'#main', 1)[-1].replace(b'\r', b'')
    if _d != 'final-br' and _b not in _seen: _seen.add(_b); OPPS.append(_d)
ENVS = {}


def env_for(d1, d2, verbose=False, tag=''):
    k = (d1, d2, verbose, tag)   # tag: separate envs whose own random state must stay in step (audit pairs)
    if k not in ENVS:
        ENVS[k] = ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=1, num_threads=1, seed=1, deck1=d1, deck2=d2,
                              max_options=MAXOPT, n_history_actions=32, play_mode='self', async_reset=False, greedy_reward=False,
                              timeout=600, oppo_info=False, player=-1, verbose=verbose)
    return ENVS[k]


def n_legal(o):
    return int((o['actions_'][0][:, 3] != 0).sum())


def hidden_problems(o):
    """opponent's Deck and face-down cards must carry no id; own Deck rows must be sorted by card (no deck order)"""
    bad = []; deck = []
    for r in o['cards_'][0]:
        if r[2] == 0: continue
        cid = (int(r[0]) << 8) | int(r[1])
        if r[4] == 1 and cid and (r[2] == 1 or (r[2] in (3, 4) and int(r[5]) in (2, 6, 7))):
            bad.append('opponent hidden card visible')
        if r[4] == 0 and r[2] == 1: deck.append(CID2CODE.get(cid, 0))
    if deck != sorted(deck): bad.append('own deck order visible')
    return bad


def no_card_options(o):
    """card-selection options that lost their card (the engine's 'spec not found' fallback)"""
    n = 0
    for r in o['actions_'][0]:
        if r[3] == 0: break
        if r[3] in (3, 4, 9, 12) and not r[5] and r[0] == 0 and r[1] == 0 and r[2] == 0: n += 1
    return n


# ---------------- fingerprint: fixed lab lines + seeded random games ----------------
def replay_line(rec):
    env = env_for('final-br', 'o_typhoon')
    YCORE.set_forced_hand(0, rec['order']); YCORE.set_duel_seed(rec['seed'])
    if hasattr(YCORE, 'set_forced_draws'): YCORE.set_forced_draws(0, list(rec.get('draws') or []) + [0] * 24)
    o, inf = env.reset(); YCORE.set_duel_seed(-1); YCORE.set_forced_hand(0, [])
    h = hashlib.sha1(); drift = 0; hid = []; nocard = 0; states = []
    for x in rec['acts']:
        for k in K: h.update(np.ascontiguousarray(o[k]).tobytes())
        if x >= max(1, n_legal(o)): drift += 1; break
        hid += hidden_problems(o); nocard += no_card_options(o)
        if len(states) < 40 and n_legal(o) > 1: states.append({k: o[k].copy() for k in K})
        o, rw, te, tr, inf = env.step(np.array([x], np.int32))
        if te[0] or tr[0]: break
    if hasattr(YCORE, 'set_forced_draws'): YCORE.set_forced_draws(0, [0] * 24)
    return h.hexdigest()[:16], drift, hid, nocard, states


def random_game(opp, seed, steps=500):
    env = env_for('final-br', opp)
    rng = np.random.default_rng(seed)
    YCORE.set_duel_seed(seed); o, inf = env.reset(); YCORE.set_duel_seed(-1)
    h = hashlib.sha1(); hid = []; nocard = 0; over = 0
    for _ in range(steps):
        for k in K: h.update(np.ascontiguousarray(o[k]).tobytes())
        hid += hidden_problems(o); nocard += no_card_options(o); n = max(1, n_legal(o)); over += int(n >= MAXOPT)
        o, rw, te, tr, inf = env.step(np.array([int(rng.integers(0, n))], np.int32))
        if te[0] or tr[0]: break
    return h.hexdigest()[:16], hid, nocard, over


t0 = time.time()
lines = [json.loads(l) for l in open(a.lines)] if os.path.exists(a.lines) else []
fp = {}; drift = 0; hid = collections.Counter(); nocard = 0; over = 0; STATES = []
for i, rec in enumerate(lines):
    hsh, d, hp, nc, st = replay_line(rec)
    fp[f'line:{rec.get("file", i)}'] = hsh; drift += d; nocard += nc; STATES += st
    for x in hp: hid[x] += 1
for j, opp in enumerate(OPPS + ['final-br']):
    for s in (11, 12):
        hsh, hp, nc, ov = random_game(opp, 1000 * (j + 1) + s)
        fp[f'random:{opp}:{s}'] = hsh; nocard += nc; over += ov
        for x in hp: hid[x] += 1
# determinism: the same seeded game replayed in another env (whose own random state differs) must give the same hash.
# The planner relies on this to replay deals exactly.
det_bad = []
for j, opp in enumerate(OPPS + ['final-br']):
    k = f'random:{opp}:11'
    burn = env_for('final-br', opp, False, 'det'); YCORE.set_duel_seed(777 + j); burn.reset(); YCORE.set_duel_seed(-1)
    for _ in range(30):
        burn.step(np.array([0], np.int32))
    ENVS[('final-br', opp, False, '')], keep = burn, ENVS.get(('final-br', opp, False, ''))
    hsh, _, _, _ = random_game(opp, 1000 * (j + 1) + 11)
    ENVS[('final-br', opp, False, '')] = keep
    if hsh != fp[k]: det_bad.append(opp)
res('replay exact', not det_bad, 'ok' if not det_bad else f'same seeded game gave a different result in another env: {det_bad}')
if a.write_goldens:
    json.dump(dict(made=time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime()), fingerprints=fp), open(a.goldens, 'w'), indent=1)
    notes.append(f'goldens written ({len(fp)})')
gold = json.load(open(a.goldens))['fingerprints'] if os.path.exists(a.goldens) else {}
diff = [k for k in fp if k in gold and gold[k] != fp[k]]
missing = [k for k in gold if k not in fp]
res('fingerprint', bool(gold) and not diff and not missing and drift == 0,
    f'{len(fp) - len(diff)}/{len(fp)} match goldens' + (f'; changed: {diff[:4]}' if diff else '') + (f'; drift {drift}' if drift else '')
    + ('' if gold else '; NO GOLDENS'))
res('hidden', not hid, 'ok' if not hid else dict(hid))
res('no-card options', nocard == 0, f'{nocard} card-selection options without a card')
res('option cap', over == 0, f'{over} decisions at or over {MAXOPT} options')

# ---------------- inputs: features vs the engine's own menu text (Linux, full mode) ----------------
if a.mode == 'full':
    import ctypes, tempfile
    LIBC = ctypes.CDLL(None)
    tmp = tempfile.TemporaryFile(mode='w+'); saved = os.dup(1); sys.stdout.flush(); os.dup2(tmp.fileno(), 1); pos = [0]

    def read_new():
        LIBC.fflush(None); sys.stdout.flush(); tmp.seek(pos[0]); t = tmp.read(); pos[0] = tmp.tell(); return t
    import sqlite3
    cdb = os.path.join(os.path.dirname(os.path.dirname(ygoenv.__file__)), '..', 'assets', 'locale', 'en', 'cards.cdb')
    for c in [cdb, os.path.join(RUN, '..', 'ygo-agent', 'assets', 'locale', 'en', 'cards.cdb'), '/tmp/ext/ygo-agent/assets/locale/en/cards.cdb']:
        if os.path.exists(c): cdb = c; break
    db = sqlite3.connect(cdb); NAME = {}
    for c in CODES[:999]:   # every card with its own model slot
        r = db.execute('select name from texts where id=?', (c,)).fetchone()
        if r: NAME[c] = r[0]
    NAMES = sorted(set(NAME.values()), key=len, reverse=True)
    LOCL = {1: '', 2: 'h', 3: 'm', 4: 's', 5: 'g', 6: 'r', 7: 'x'}

    def name_in(t):
        for n in NAMES:
            if n in t: return n
        return None

    def menu_of(text, tp):
        blocks = re.split(r'\nMessage (select_\w+|announce_\w+|sort_\w+)', '\n' + text)
        if len(blocks) < 3: return None, None
        head = None; opts = []
        for l in blocks[-1].splitlines():
            if not l.startswith(f'{tp} '): continue
            m = re.match(r'^(\d+): (.*)$', l[2:])
            if m: opts.append(m.group(2))
            elif head is None: head = l[2:]
        return head, opts

    mism = collections.Counter(); ex = []; eq_bad = 0; checked = 0; big_ids = 0; over_menu = 0
    rng = np.random.default_rng(int(time.time()))
    for g in range(a.audit_games):
        opp = (OPPS + ['final-br'])[g % (len(OPPS) + 1)]; s = int(rng.integers(1, 2**31 - 1))
        ev, en = env_for('final-br', opp, True, 'audit'), env_for('final-br', opp, False, 'audit')
        YCORE.set_duel_seed(s); ov, iv = ev.reset(); YCORE.set_duel_seed(-1); txt = read_new()
        YCORE.set_duel_seed(s); on, inn = en.reset(); YCORE.set_duel_seed(-1)
        for step in range(1500):
            if any(not np.array_equal(ov[k], on[k]) for k in K): eq_bad += 1
            tp = int(iv['to_play'][0]); n = n_legal(ov)
            for r in ov['cards_'][0]:
                if ((int(r[0]) << 8) | int(r[1])) >= 999: big_ids += 1   # 999 is the shared overflow slot
            head, menu = menu_of(txt, tp)
            if menu is not None and n:
                if len(menu) > MAXOPT: over_menu += 1
                acts = ov['actions_'][0]; cards = ov['cards_'][0]; msg = int(acts[0][3])
                if msg in (1, 2, 3, 4, 5, 9, 12) and len(menu) >= n:   # menus whose lines name the option's own card
                    for i in range(n):
                        r = acts[i]
                        if r[5] or r[4] == 9: continue   # finish / cancel
                        cid = (int(r[1]) << 8) | int(r[2]); fn = NAME.get(CID2CODE.get(cid, 0)) if cid else None
                        line = menu[i]
                        if msg == 12:   # select_sum offers only the cards that can start a valid total, so options are a
                            sp_ = int(r[0])   # subset of the menu: match each option to its menu line by zone, not by position
                            if sp_ <= 0: continue
                            cr = cards[sp_ - 1]; zs = ('o' if int(cr[4]) else '') + LOCL.get(int(cr[2]), '?') + str(int(cr[3]))
                            line = next((x for x in menu if x.endswith(f'({zs})')), None)
                            if line is None:
                                mism['sum-zone'] += 1
                                if len(ex) < 5: ex.append(f'sum option at {zs} not in menu {menu[:6]}')
                                continue
                        tn = name_in(head) if (msg == 5 and head) else name_in(line)
                        if tn is None or fn is None: continue   # menu line names no card (e.g. effect yes/no) or option has none
                        checked += 1
                        if tn != fn and tn not in fn and fn not in tn:
                            mism['card'] += 1
                            if len(ex) < 5: ex.append(f'{line[:60]} vs {fn}')
                        m = re.search(r'\((o?)([hmsgrx]?)(\d+)\w?\)', line)
                        sp = int(r[0])
                        if m and sp > 0 and msg in (1, 2, 3, 4, 9, 12):
                            if LOCL.get(int(cards[sp - 1][2])) != m.group(2):
                                mism['location'] += 1
                                if len(ex) < 5: ex.append(f'{menu[i][:60]} vs loc {int(cards[sp - 1][2])}')
            if n_legal(on) != n: eq_bad += 1; break   # the two engines disagree: stop this game
            x = int(rng.integers(0, max(1, n)))
            ov, rw, te, tr, iv = ev.step(np.array([x], np.int32)); txt = read_new()
            on, rw2, te2, tr2, inn = en.step(np.array([x], np.int32))
            if te[0] or tr[0]: break
    tmp.seek(0); spec_fallback = len(re.findall(r'(?m)Spec2index|^specs: ', tmp.read()))
    sys.stdout.flush(); os.dup2(saved, 1)
    ok = not mism and eq_bad == 0 and big_ids == 0 and over_menu == 0 and spec_fallback == 0 and checked > 1000
    res('inputs', ok, f'{checked} options checked in {a.audit_games} games; mismatches {dict(mism)}; training!=verbose {eq_bad}; '
        f'ids>=999 {big_ids}; menus>{MAXOPT} {over_menu}; spec fallbacks {spec_fallback}' + (f'; e.g. {ex}' if ex else ''))

# ---------------- data: recorded examples ----------------
if a.shards:
    bad = collections.Counter(); n_rows = 0; n_files = 0; old_engine = []
    for f in a.shards:
        try:
            with np.load(f) as z:
                act = z['act']; A = z['actions_']; C = z['cards_']; mem = z['mem']
        except Exception as ex_:
            bad['unreadable'] += 1; continue
        n_files += 1; n_rows += len(act)
        legal = (A[:, :, 3] != 0).sum(1)
        bad['illegal move'] += int(((act < 0) | (act >= np.maximum(legal, 1))).sum())
        bad['memory not finite'] += int((~np.isfinite(mem)).any(1).sum())
        if A.shape[1] < 48: old_engine.append(os.path.basename(f) + f' ({A.shape[1]} options)')
        for i in range(0, len(act), max(1, len(act) // 20)):   # sample rows for the deck-order check
            deck = [CID2CODE.get((int(r[0]) << 8) | int(r[1]), 0) for r in C[i] if r[2] == 1 and r[4] == 0]
            if deck != sorted(deck): old_engine.append(os.path.basename(f) + ' (deck order visible)'); break
    bad = {k: v for k, v in bad.items() if v}
    res('data', not bad and not old_engine, f'{n_files} files, {n_rows} examples; problems {bad or "none"}'
        + (f'; made with an old engine: {old_engine[:4]}' if old_engine else ''))

# ---------------- model ----------------
if a.model:
    import torch
    from model import RNNAgent
    ck = torch.load(a.model, map_location='cpu', weights_only=False); sd = ck.get('model', ck)
    nonfinite = [k for k, v in sd.items() if torch.is_tensor(v) and v.is_floating_point() and not torch.isfinite(v).all()]
    m = RNNAgent(); m.load_state_dict(sd, strict=False); m.eval()
    vals = []; ok_probs = True
    with torch.no_grad():
        for st in STATES[:200]:
            ob = {k: torch.from_numpy(st[k]) for k in K}
            z = torch.zeros(1, m.rnn_c); r1, r2 = (z, z.clone()), (z.clone(), z.clone())
            (_, _), lg, v, _ = m.step(ob, r1, r2, torch.tensor([True]), torch.zeros(1, dtype=torch.bool))
            nl = max(1, int((st['actions_'][0][:, 3] != 0).sum()))
            pr = torch.softmax(lg[0, :nl], -1)
            if not torch.isfinite(pr).all() or abs(float(pr.sum()) - 1) > 1e-3: ok_probs = False
            vals.append(float(v.flatten()[0]))
    vals = np.array(vals) if vals else np.zeros(1)
    res('model', not nonfinite and ok_probs and np.isfinite(vals).all() and np.abs(vals).max() <= 1.5,
        f'{os.path.basename(a.model)}: non-finite weights {len(nonfinite)}; move probabilities ok {ok_probs}; '
        f'values {vals.min():.2f}..{vals.max():.2f} on {len(vals)} positions')

# ---------------- training log (PC) ----------------
if a.train_log and os.path.exists(a.train_log):
    tail = open(a.train_log, encoding='utf-8', errors='replace').read()[-60000:].splitlines()
    rows = [l for l in tail if 'global_step=' in l][-30:]
    probs = []
    if not rows: probs.append('no progress lines')
    else:
        def g(l, k):
            m = re.search(rf' {k}=([-\d.e+nai]+)', l); return float(m.group(1)) if m else None
        for l in rows:
            if re.search(r'=\s*nan|=\s*-?inf', l, re.I): probs.append('NaN in log'); break
        sps = [g(l, 'SPS') for l in rows if g(l, 'SPS')]; kl = [g(l, 'kl') for l in rows if g(l, 'kl') is not None]
        ent = [g(l, 'ent') for l in rows if g(l, 'ent') is not None]; vl = [g(l, 'v') for l in rows if g(l, 'v') is not None]
        if sps and os.name == 'nt' and np.median(sps) < 600: probs.append(f'slow: {np.median(sps):.0f} moves/sec')   # PC GPU trainer only
        if kl and max(kl) > 0.1: probs.append(f'KL spike {max(kl):.3f}')
        if ent and min(ent) < 0.15: probs.append(f'entropy collapsed {min(ent):.2f}')
        if vl and max(vl) > 1.0: probs.append(f'value loss {max(vl):.2f}')
        age = time.time() - os.path.getmtime(a.train_log)
        if age > 900: probs.append(f'log {age / 60:.0f} min old')
    res('trainlog', not probs, '; '.join(probs) or f'{len(rows)} recent lines normal')

if hasattr(YCORE, 'engine_errors'):
    ne = int(YCORE.engine_errors())
    res('engine errors', ne == 0, f'{ne} games ended by an engine error' + (f'; last: {YCORE.last_engine_error()}' if ne else ''))
else:
    res('engine errors', False, 'engine too old: no error counter (games with an engine error crash the process)')
fails = [k for k, v in results.items() if not v['ok']]
line = (f'BUGCHECK {"PASS" if not fails else "FAIL"} ({a.mode}{", " + a.who if a.who else ""}, {time.time() - t0:.0f}s): '
        + ' | '.join(f'{k}: {"ok" if v["ok"] else "FAIL"} - {v["detail"]}' for k, v in results.items()) + (f' | {"; ".join(notes)}' if notes else ''))
print(line, flush=True)
if a.hub:
    try:
        import hubsync
        h = hubsync.Hub(open(os.devnull, 'w'))
        if h.ok(): h.log(line[:1500])
    except Exception:
        pass
if a.report:
    json.dump(dict(time=time.time(), ok=not fails, fails=fails, results=results, line=line), open(a.report, 'w'), indent=1)
sys.exit(0 if not fails else 1)
