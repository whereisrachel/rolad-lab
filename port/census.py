# Opener census: the trained AI plays ROLAD going first against an opponent deck (the AI also pilots the opponent).
# For every game: ROLAD's opening hand, its whole turn-1 line (engine text), the board it ends turn 1 on, and who won.
#   python census.py MODEL --opp o_typhoon --games 100 --run /tmp/h2hrun --out census_typhoon   (writes .log, .json, .md)
import argparse, os, sys, re, json, sqlite3, ctypes
import numpy as np, torch
torch.set_num_threads(1)
LIBC = ctypes.CDLL(None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model import RNNAgent
from convert import load_into

p = argparse.ArgumentParser()
p.add_argument('model'); p.add_argument('--opp', default='o_typhoon'); p.add_argument('--rolad', default='final-br')
p.add_argument('--games', type=int, default=100); p.add_argument('--run', default='/tmp/h2hrun'); p.add_argument('--seed', type=int, default=7)
p.add_argument('--hide-ids', action='store_true', help='zero card ids (for models trained on the original engine)')
p.add_argument('--cdb', default=None); p.add_argument('--out', required=True)
p.add_argument('--sample', type=float, default=0, help='>0: ROLAD samples its moves at this temperature (as in training) instead of always taking the top move')
a = p.parse_args()
out = os.path.abspath(a.out)


def load(path):
    m = RNNAgent()
    if path.endswith('.pt'):
        ck = torch.load(path, map_location='cpu', weights_only=False)
        m.load_state_dict(ck['model'] if 'model' in ck else ck, strict=False)
    else:
        load_into(m, path)
    return m.eval()


if os.environ.get('CENSUS_CHILD') != '1':   # parent: re-run self with stdout (engine text) going to the .log file
    import subprocess
    env = dict(os.environ, CENSUS_CHILD='1')
    with open(out + '.log', 'w') as f:
        subprocess.run([sys.executable, '-u'] + sys.argv, stdout=f, stderr=subprocess.DEVNULL, env=env, check=True)
    # ---------- parse ----------
    codes = [int(l.split()[0]) for l in open(os.path.join(a.run, 'code_list_ours.txt')) if l.strip()]
    cdb = a.cdb or next(c for c in ['/tmp/ext/ygo-agent/assets/locale/en/cards.cdb', os.path.join(os.path.dirname(__file__), '..', '..', 'win', 'engine', 'assets', 'locale', 'en', 'cards.cdb')] if os.path.exists(c))
    db = sqlite3.connect(cdb); names = dict(db.execute('select id, name from texts').fetchall())
    nm = lambda cid: names.get(codes[cid - 1], str(codes[cid - 1])) if 0 < cid <= len(codes) else '?'
    snaps = {}; first = {}
    for l in open(out + '.snap.jsonl'):
        r = json.loads(l); snaps[(r['g'], r['s'])] = r
        if r['g'] not in first: first[r['g']] = r   # ROLAD's first decision of the game = its opening hand
    lines = open(out + '.log', errors='replace').read().splitlines()
    games = []; cur = None; menu = {}
    for l in lines:
        m = re.match(r'^=== GAME (\d+) ===', l)
        if m: cur = {'g': int(m.group(1)), 'hand': [], 't1': [], 'last_s': None, 'turn': 0}; games.append(cur); continue
        if cur is None: continue
        if re.match(r'^0 Your turn\.', l) or re.match(r'^1 Your turn\.', l): cur['turn'] += 1; continue
        m = re.match(r'^0 (\d+): (.*)$', l)
        if m:
            if m.group(1) == '1': menu = {}
            menu[int(m.group(1))] = m.group(2); continue
        m = re.match(r'^>> P(\d) picks option (\d+) #s(\d+)', l)
        if m:
            if m.group(1) == '0' and cur['turn'] <= 1:
                txt = menu.get(int(m.group(2)), '?')
                if not re.match(r'^(o?[msh]\d+|face-(up|down) (attack|defense)|Special Summon|End phase\.)$', txt): cur['t1'].append(txt)
                cur['last_s'] = int(m.group(3))
            menu = {}; continue
        m = re.match(r'^=== END GAME (\d+): winner seat (\d)', l)
        if m: cur['rolad_won'] = m.group(2) == '0'
    recs = []
    for g in games:
        if 'rolad_won' not in g: continue
        s0 = first.get(g['g']); sl = snaps.get((g['g'], g['last_s'])) if g['last_s'] is not None else None
        rec = {'game': g['g'], 'won': g['rolad_won'], 'hand': [nm(c) for c in s0['hand']] if s0 else [],
               't1_line': g['t1'],
               'board_monsters': [nm(c) for c in sl['mzone']] if sl else [], 'board_spells_traps': [nm(c) for c in sl['szone']] if sl else [],
               'hand_after_t1': [nm(c) for c in sl['hand']] if sl else []}
        recs.append(rec)
    json.dump(recs, open(out + '.json', 'w'), indent=1)
    # ---------- summary ----------
    from collections import Counter
    n = len(recs); w = sum(r['won'] for r in recs)
    md = [f'# AI opener census: ROLAD ({a.rolad}) going first vs {a.opp}', f'Model: {os.path.basename(a.model)} (AI pilots both decks) | games: {n} | ROLAD won {w} ({100 * w / max(n, 1):.0f}%)', '']
    cm = Counter(c for r in recs for c in set(r['board_monsters'])); cs = Counter(c for r in recs for c in set(r['board_spells_traps']))
    md.append('## Cards on ROLAD\'s field at the end of turn 1 (share of games, ROLAD win rate when present)')
    for c, k in (cm + cs).most_common(20):
        ww = [r['won'] for r in recs if c in r['board_monsters'] or c in r['board_spells_traps']]
        md.append(f'- {c}: {100 * k / n:.0f}% of games, won {100 * np.mean(ww):.0f}%')
    nb = Counter(len(r['board_monsters']) for r in recs)
    md.append(''); md.append('## Monsters on board after turn 1 → ROLAD win rate')
    for k in sorted(nb):
        ww = [r['won'] for r in recs if len(r['board_monsters']) == k]; md.append(f'- {k} monsters: {len(ww)} games, won {100 * np.mean(ww):.0f}%')
    md.append(''); md.append('## Every game (hand → turn-1 line → end board)')
    for r in recs:
        md.append(f"### Game {r['game']} — {'WIN' if r['won'] else 'loss'}")
        md.append('Hand: ' + ', '.join(r['hand']))
        md.append('Line: ' + ' → '.join(r['t1_line']))
        md.append('Board: monsters [' + ', '.join(r['board_monsters']) + '] | spells/traps [' + ', '.join(r['board_spells_traps']) + '] | hand left [' + ', '.join(r['hand_after_t1']) + ']')
        md.append('')
    open(out + '.md', 'w').write('\n'.join(md))
    print(f'{n} games, ROLAD won {w}; wrote {out}.md / .json / .log')
    sys.exit(0)

# ---------- child: play ----------
import ygoenv
from ygoai.utils import init_ygopro
os.chdir(a.run)
init_ygopro('YGOPro-v1', 'english', os.path.join(a.run, 'decks'), os.path.join(a.run, 'code_list_ours.txt'))
env = ygoenv.make(task_id='YGOPro-v1', env_type='gymnasium', num_envs=1, num_threads=1, seed=a.seed, deck1=a.rolad, deck2=a.opp,
                  max_options=128, n_history_actions=32, play_mode='self', async_reset=False, greedy_reward=False, timeout=600,
                  oppo_info=False, verbose=True, player=-1)
m = load(a.model)
K = ('cards_', 'global_', 'actions_', 'h_actions_')
snapf = open(out + '.snap.jsonl', 'w')


def snap(c):   # own cards by location (ids), from the view of the player to move
    c = c[0]; own = c[c[:, 4] == 0]; ids = lambda loc: [int(x[0]) * 256 + int(x[1]) for x in own[own[:, 2] == loc] if int(x[0]) * 256 + int(x[1]) > 0]
    return {'hand': ids(2), 'mzone': ids(3), 'szone': ids(4), 'grave': ids(5), 'banished': ids(6)}


for g in range(1, a.games + 1):
    LIBC.fflush(None); print(f'=== GAME {g} ===', flush=True)
    if g == 1:
        obs, info = env.reset()
    else:   # envpool-style auto-reset: the step after a finished game starts the next one (its action is ignored)
        obs, _, _, _, info = env.step(np.zeros(1, np.int32))
    tp = info['to_play']; r1, r2 = m.init_rnn_state(1), m.init_rnn_state(1); done = np.zeros(1, bool); main_player = np.zeros(1, np.int64); s = 0
    while True:
        o = {k: torch.tensor(obs[k]) for k in K}
        if a.hide_ids: o['cards_'][..., :2] = 0
        if int(tp[0]) == 0:
            raw = np.asarray(obs['cards_']); snapf.write(json.dumps(dict(g=g, s=s, **snap(raw))) + '\n')
        with torch.no_grad():
            (r1, r2), lg, v, _ = m.step(o, r1, r2, torch.from_numpy(tp == main_player), torch.from_numpy(done))
        act = lg.argmax(-1)
        if a.sample > 0 and int(tp[0]) == 0:
            act = torch.distributions.Categorical(logits=lg / a.sample).sample()
        LIBC.fflush(None); print(f'>> P{int(tp[0])} picks option {int(act[0]) + 1} #s{s}', flush=True)
        obs, rew, te, tr, info = env.step(act.numpy().astype(np.int32)); done = te | tr
        win = int(tp[0]) if rew[0] > 0 else 1 - int(tp[0])
        tp = info['to_play']; s += 1
        if done[0]:
            LIBC.fflush(None); print(f'=== END GAME {g}: winner seat {win} ===', flush=True)
            break
snapf.close()
