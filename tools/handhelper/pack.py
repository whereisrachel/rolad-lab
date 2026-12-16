# Dec 13 packer: all runb.py outputs (all_*.out in the current folder) -> ONE data.json for the hand helper page.
# Fine for a few thousand hands. For all 401,478 hands write a sharded version (see README-CLAUDE-CODE.md, step 5).
# Record R[i] = [hand (sorted passcodes), used hand cards, {deck passcode: times picked from Deck}, end monsters,
#                end Spell/Trap + Pendulum zone cards, cards left in hand, [[step string id, [sub-step string ids]], ...]]
# S = string table ([[Card Name]] marks a card chip). cards = {passcode: [name, kind]}, kinds = {name: kind}, deck = {passcode: copies}.
import json, sys, glob, collections, sqlite3, re, os
sys.argv = [sys.argv[0]]
from parse import parse, NM
RT = os.environ.get('RT', '/tmp/rtcur')
con = sqlite3.connect(os.environ.get('CDB', RT + '/ygo-agent/assets/locale/en/cards.cdb'))
TY = {i: t for i, t in con.execute('select id,type from datas')}
DECKF = os.environ.get('DECK', RT + '/run/decks/final-br.ydk')
deck = [int(x) for x in open(DECKF).read().split('#extra')[0].split() if x.isdigit()]
extra = [int(x) for x in open(DECKF).read().split('#extra')[1].split('!side')[0].split() if x.isdigit()]
BYN = {}
for c in set(deck + extra): BYN[NM[c]] = c
S = {}; SL = []
def sid(t):
    if t not in S: S[t] = len(SL); SL.append(t)
    return S[t]
recs = []; seen = set()
for f in sorted(glob.glob('all_*.out')):
    for l in open(f):
        try: r = json.loads(l)
        except Exception: continue
        if not r.get('ok') or not r.get('board'): continue
        k = tuple(sorted(r['h']))
        if k in seen: continue
        seen.add(k)
        acts, used, dp = parse(r)
        u = [c for c in r['h'] if NM[c] in used]
        dpc = {str(BYN[n]): v for n, v in dp.items() if n in BYN}
        b = r['board']
        recs.append([sorted(r['h']), sorted(u), dpc, b.get('mz', []), b.get('sz', []), b.get('hand', []), [[sid(h), [sid(x) for x in s]] for h, s in acts]])
def kind(c):
    t = TY.get(c, 0)
    if t & 0x4000000: return 'link'
    if t & 0x1000000: return 'pen'
    if t & 0x80 and t & 1: return 'rit'
    if t & (0x40 | 0x2000 | 0x800000): return 'ext'
    if t & 2: return 'spell'
    if t & 4: return 'trap'
    return 'eff'
names = set()
for t in SL: names.update(re.findall(r'\[\[(.+?)\]\]', t))
cards = {str(c): [NM[c], kind(c)] for c in set(deck + extra) | {c for r in recs for c in r[3] + r[4] + r[5]}}
for n in names:
    c = next((i for i, x in NM.items() if x == n), None)
    if c and str(c) not in cards: cards[str(c)] = [n, kind(c)]
kinds = {v[0]: v[1] for v in cards.values()}
cnt = collections.Counter(deck)
json.dump(dict(cards=cards, kinds=kinds, deck={str(c): n for c, n in cnt.items()}, S=SL, R=recs), open('data.json', 'w'), separators=(',', ':'))
print(len(recs), 'hands', len(SL), 'strings', round(len(open('data.json').read()) / 1e6, 2), 'MB')
