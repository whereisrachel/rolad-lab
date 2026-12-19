# Turns the engine's log lines of one runb.py record into readable steps (from the Dec 13 hand helper build).
# env: CDB = cards.cdb (default rt/ygo-agent/assets/locale/en/cards.cdb), DECK = final-br.ydk
# usage (check one hand): parse.py OUT.jsonl <i>
import json, re, sys, os, sqlite3, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from field import Field
RT = os.environ.get('RT', '/tmp/rtcur')
con = sqlite3.connect(os.environ.get('CDB', RT + '/ygo-agent/assets/locale/en/cards.cdb'))
NM = {i: n for i, n in con.execute('select id,name from texts')}
TYPE = {NM[i]: t for i, t in con.execute('select id,type from datas') if i in NM}
ARROWS = {NM[i]: d for i, t, d in con.execute('select id,type,def from datas') if t & 0x4000000 and i in NM}
def zone_name(zone, n):
    k = int(zone[1])
    if zone[0] == 'm': return f'Main Monster Zone {k}' if k < 6 else ('left' if k == 6 else 'right') + ' Extra Monster Zone'
    if k == 6: return 'Field Zone'
    if TYPE.get(n, 0) & 0x1000000: return ('left' if k == 1 else 'right') + ' Pendulum Zone'
    return f'Spell/Trap Zone {k}'
LEAVE = {'was sent to the graveyard': 'sent to the GY', 'was banished': 'banished', 'destroyed': 'destroyed', 'returned to hand': 'returned to your hand',
         'returned to your deck': 'shuffled into the Deck', 'returned to your extra deck': 'returned to the Extra Deck', 'tribute': 'Tributed'}
LEFT = re.compile(r'\[\[(.+?)\]\] leaves the field: (.+)$')
cut = lambda t: t.split(' → ', 1) + [''] if ' → ' in t else [t, '']       # text, zone
LOCN = {'h': 'hand', 'g': 'GY', 'm': 'field', 's': 'Spell/Trap Zone', 'x': 'Extra Deck', 'r': 'banishment', 'p': 'Pendulum Zone', 'f': 'Field Zone'}
def where(spec):
    if spec.isdigit(): return 'Deck'
    mm = re.match(r'([a-z]+)\d+', spec)
    return LOCN.get(mm.group(1)[-1], spec) if mm else spec
def card_spec(s):
    mm = re.match(r'^(.*?)\s?\((\w+)\)$', s.strip())
    return (mm.group(1).strip(), mm.group(2)) if mm else (s.strip(), None)
def clean(log):
    """the engine names ROLAD's side Agent or Alice, at random per game: always Agent here"""
    return ['0 Agent' + x[7:] if x[:8] in ('0 Alice ', '0 Alice:') else x for x in log]


def parse(rec):
    """-> steps [head, sub-lines, field changes], names used from hand, Deck picks. Field changes = {zone: (card name, face-down?) or None}
    from the start to the end of the step; parse.last_field holds the tracker after the turn."""
    L = clean(rec['log']); menu = []; prompt = ''; acts = []; cur = None; used = set(); deckpick = collections.Counter()
    F = Field(ARROWS); seen = [{}]; last = max((k for k, l in enumerate(L) if l.startswith('### P0')), default=-1); parse.at_last = None
    def close():
        if not acts: return
        now = F.state(); old = seen[0]; acts[-1][2] = {p: now.get(p) for p in sorted(set(now) | set(old)) if now.get(p) != old.get(p)}; seen[0] = now
    def new(t): nonlocal cur; close(); cur = [t, [], {}]; acts.append(cur)
    def sub(t, again=False):
        if cur is None: new('Start of turn')
        if again or not cur[1] or cur[1][-1] != t: cur[1].append(t)
    for k, l in enumerate(L):
        if "Bob's turn" in l: break
        if k == last: parse.at_last = (F.side('m'), F.side('s'))      # what runb.py's board snapshot must show
        if l.startswith('Player 0 chose'):
            if not pend_marker[0] and menu:   # forced single choice
                choose(0, menu, prompt, sub, new, used, deckpick)
            pend_marker[0] = False; F.line(l); continue
        if l.startswith('### P0'):
            pend_marker[0] = True
            choose(int(l.split()[2]), menu, prompt, sub, new, used, deckpick); continue
        if cur is None and l[2:].startswith(('You ', 'Your card', 'Card ')): new('Start of turn')
        moved = F.line(l); t = l[2:]
        mm = re.match(r'(\d+): (.*)', t)
        if mm:
            if mm.group(1) == '1': menu = []
            menu.append(mm.group(2)); continue
        if t.startswith('Select') or t.endswith(':'): prompt = t; menu = []; continue
        if not moved: ev(t, sub, used, deckpick); continue
        way, n, zone, how = moved[:4]; to = ' → ' + zone_name(zone, n)
        if way == 'out':
            # a Normal Spell / Trap that has resolved just goes to the GY: not worth a line
            if how == 'was sent to the graveyard' and zone[0] == 's' and TYPE.get(n, 0) & 6 and not TYPE.get(n, 0) & 0xE0000 and F.act.get(n) == zone: continue
            sub(f'[[{n}]] leaves the field: {LEAVE[how]}', True)
        elif how == 'set': sub(f'Set [[{n}]]' + to, True)
        elif how == 'activate':
            if cur and cur[0].startswith((f'Activate [[{n}]] (from hand)', f'Chain [[{n}]] (from hand)')) and ' → ' not in cur[0]:
                cur[0] = cur[0].replace(' — Put in Pendulum Zone', '').replace(' (from hand)', ' (from hand)' + to, 1)
            else: sub(f'[[{n}]] goes face-up' + to, True)
        elif how == 'equip': sub(f'equip [[{n}]] to [[{moved[4]}]]' + to, True)
        elif how.startswith('placed'):
            if how[-1] == 'h': used.add(n)
            sub(f'place [[{n}]] from ' + {'g': 'the GY', 'h': 'your hand', 'r': 'banishment'}.get(how[-1], 'the Deck') + to, True)
        else: sub(f'[[{n}]] is Summoned' + to, True)
    close(); parse.last_field = F
    return [tidy(a) for a in acts], used, deckpick
NAME = lambda t: (re.search(r'\[\[(.+?)\]\]', t) or [None, None])[1]
def tidy(a):
    head, subs, delta = a; hn = NAME(head)
    summon_act = head.startswith('Special Summon') or 'Link Summon' in head
    # cards that leave the field: drop the "pick" line that chose them, and say when they were material
    subs = list(subs); k = 0; mats = {}
    while k < len(subs):
        m = LEFT.match(subs[k])
        if m:
            n, why = m.groups(); q = next((q for q in range(k) if subs[q] in (f'pick [[{n}]] (field)', f'pick [[{n}]] (Spell/Trap Zone)')), None)
            if q is None and n in mats and why != 'destroyed': subs[k] = f'[[{n}]] leaves the field: {mats[n]}, {why}'      # a second copy (its pick line was the same)
            if q is not None and f'target [[{n}]]' not in subs[q:k]:
                extra = [NAME(x) for x in subs[:k] if x.endswith(' (Extra Deck)') and x.startswith('pick ')]
                into = hn if head.startswith('Special Summon') else extra[-1] if extra else None
                if into and why not in ('destroyed', 'Tributed'):
                    t = TYPE.get(into, 0); kind = 'Link Material' if t & 0x4000000 else 'Synchro Material' if t & 0x2000 else 'material'
                    subs[k] = f'[[{n}]] leaves the field: {kind}, {why}'; mats[n] = kind
                del subs[q]; k -= 1
        k += 1
    linked = any('Link Material' in t for t in subs)
    out = []
    for t0 in subs:
        t, z = cut(t0)[:2]; z = z and ' → ' + z; n = NAME(t); p = out[-1] if out else ''
        pm = re.match(r'pick \[\[(.+?)\]\] \((.+)\)$', p) if p else None
        if pm and pm.group(1) == n and not LEFT.match(t):
            src = pm.group(2)
            if t.endswith('added to hand'): out[-1] = f'add [[{n}]] from the {src} to your hand'; continue
            if t.endswith('added to hand from GY'): out[-1] = f'return [[{n}]] from the GY to your hand'; continue
            if t.endswith('is Summoned') and src in ('Deck', 'Extra Deck', 'GY', 'hand'): out[-1] = f'Special Summon [[{n}]] from the {src}' + z; continue
            if t.startswith('Set '): out[-1] = f'Set [[{n}]] from the {src}' + z; continue
            if t.startswith('place '): out[-1] = t + z; continue
            if t.startswith('target '): out[-1] = f'target [[{n}]]'; continue
            if t.startswith('discard ') or t.startswith('Tribute '): out[-1] = t; continue
            if t.endswith('shuffled into the Deck'): out[-1] = f'shuffle [[{n}]] from your {src} into the Deck'; continue
            if t.endswith('banished from GY') or t.endswith('banished'): out[-1] = f'banish [[{n}]] from the {src}'; continue
        if z and n == hn and ' → ' not in head and (t.endswith('is Summoned') and head.startswith(('Normal Summon', 'Special Summon')) or t.startswith('Set ') and head.startswith('Set ')):
            head += z; continue
        out.append(t + z)
    if head.startswith('Special Summon') and hn:
        t = TYPE.get(hn, 0)
        if t & 0x4000000: head = head.replace('Special Summon', 'Link Summon', 1)
        elif t & 0x2000: head = head.replace('Special Summon', 'Synchro Summon', 1)
    fin = []
    for t in out:
        pm = re.match(r'pick \[\[(.+?)\]\] \(field\)$', t)
        if pm and summon_act: fin.append(f'material: [[{pm.group(1)}]]'); continue
        if pm: fin.append(f'choose [[{pm.group(1)}]] on your field'); continue
        pm = re.match(r'pick \[\[(.+?)\]\] \(Extra Deck\)$', t)
        if pm: fin.append(f'Summon [[{pm.group(1)}]] from the Extra Deck'); continue
        pm = re.match(r'pick \[\[(.+?)\]\] \((.+)\)$', t)
        if pm: fin.append(f'choose [[{pm.group(1)}]] from the {pm.group(2)}'); continue
        fin.append(t)
    m2 = []
    for t0 in fin:
        t, z = cut(t0)[:2]; z = z and ' → ' + z
        if len(m2) >= 2 and re.match(r'choose: (Add to hand|Special Summon)$', m2[-1]) and NAME(m2[-2]) == NAME(t) and m2[-2].startswith('choose [['):
            src = re.search(r'from the (.+)$', m2[-2]); src = src.group(1) if src else 'field'; n = NAME(t)
            if t.endswith('added to hand'): m2[-2:] = [f'add [[{n}]] from the {src} to your hand']; continue
            if t.endswith('is Summoned'): m2[-2:] = [f'Special Summon [[{n}]] from the {src}' + z]; continue
        m2.append(t0)
    # "Summon X from the Extra Deck" ... "X is Summoned": one line, placed where X arrives (after its materials have left)
    res = []
    for t0 in m2:
        t, z = cut(t0)[:2]; z = z and ' → ' + z; n = NAME(t)
        if t.endswith('is Summoned'):
            q = next((q for q in range(len(res) - 1, -1, -1) if res[q] == f'Summon [[{n}]] from the Extra Deck'), None)
            if q is not None:
                del res[q]; link = TYPE.get(n, 0) & 0x4000000 and linked
                res.append(('Link Summon' if link else 'Special Summon') + f' [[{n}]] from the Extra Deck' + z); continue
            if TYPE.get(n, 0) & 0x81 == 0x81 and TYPE.get(hn, 0) & 0x82 == 0x82: res.append(f'Ritual Summon [[{n}]]' + z); continue
        if t.endswith('added to hand from Extra Deck'):
            q = next((q for q in range(len(res)) if res[q] == f'Summon [[{n}]] from the Extra Deck'), None)
            if q is not None: res[q:] = res[q + 1:]; t0 = f'add [[{n}]] from the Extra Deck to your hand'
        res.append(t0)
    if head.endswith(' — Activate'): head = head[:-11]
    return [head, res, delta]
pend_marker = [False]
def choose(k, menu, prompt, sub, new, used, deckpick):
    if k >= len(menu): return
    c = menu[k]
    if prompt.startswith('Select place') or prompt.startswith('Select position') and c.startswith('face-'):
        if not c.startswith('On ') and '?' not in c: return
    if c in ('cancel', 'No') or re.fullmatch(r'[msp]\d+', c) or c.startswith('face-'): return
    if c == 'End phase.': new('End Phase'); return
    mm = re.match(r'(.+?) \((.+\?)\)$', c)
    if mm and mm.group(1) in NMS: sub(f'[[{mm.group(1)}]]: {mm.group(2)} Yes'); return
    if prompt.startswith('Select a card and action'):
        mm = re.match(r'Summon (.+) in face-up', c)
        if mm: new(f'Normal Summon [[{mm.group(1)}]]'); used.add(mm.group(1)); return
        mm = re.match(r'Summon (.+) in face-down', c)
        if mm: new(f'Set [[{mm.group(1)}]] (face-down Defense)'); used.add(mm.group(1)); return
        mm = re.match(r'Special summon (.+)', c)
        if mm: new(f'Special Summon [[{mm.group(1)}]]'); used.add(mm.group(1)); return
        mm = re.match(r'Set (.+)', c)
        if mm: new(f'Set [[{mm.group(1)}]]'); used.add(mm.group(1)); return
        mm = re.match(r'Activate (.+?)\((\w+)\)(?: \((.*)\))?$', c)
        if mm:
            n, sp, d = mm.groups(); w = where(sp)
            if w == 'hand': used.add(n)
            new(f'Activate [[{n}]] ({"from " + w if w in ("hand", "GY", "Extra Deck", "banishment") else "on the " + w})' + (f' — {d}' if d and d != 'default' else '')); return
        new(c); return
    if prompt.startswith('Select chain'):
        mm = re.match(r'(.+?)\((\w+)\)(?: \((.*)\))?$', c)
        if mm:
            n, sp, d = mm.groups(); w = where(sp)
            if w == 'hand': used.add(n)
            new(f'Chain [[{n}]] ({"from " + w if w in ("hand", "GY", "Extra Deck", "banishment") else "on the " + w})' + (f' — {d}' if d and d != 'default' else '')); return
    mm = re.match(r'On (\w+), Activate Trigger Effect of (.+)\?$', c)
    if mm:
        w = where(mm.group(1)); new(f'Activate the trigger effect of [[{mm.group(2)}]]' + ('' if w == 'field' else f' (in the {w})')); return
    if c == "Activate this card's effect now?": sub('apply its effect now: yes'); return
    mm = re.match(r'(.+?) \((.+\?)\)$', c)
    if mm and mm.group(1) in NMS: sub(f'[[{mm.group(1)}]]: {mm.group(2)} Yes'); return
    if prompt.startswith('Select an option'):
        mm = re.match(r'(.+?) \((.+)\)$', c)
        if mm and mm.group(1) in NMS: sub(f'choose effect: {mm.group(2)}'); return
        sub(f'choose: {c}'); return
    if prompt.startswith('Select'):
        n, sp = card_spec(c)
        if sp is None: sub(f'choose: {c}'); return
        w = where(sp)
        if w == 'hand': used.add(n)
        if w == 'Deck': deckpick[n] += 1
        sub(f'pick [[{n}]] ({w})'); return
    sub(c)
def ev(t, sub, used, deckpick):
    mm = re.match(r'Card (\w+) \((.+)\) returned to hand\.', t)
    if mm:
        w = where(mm.group(1)); sub(f'[[{mm.group(2)}]] added to hand' + ('' if w == 'Deck' else f' from {w}')); return
    mm = re.match(r'You (?:special summoning|summoning|flip summoning) (.+?) \(', t) or re.match(r'Agent summoning (.+?) \(', t)
    if mm: sub(f'[[{mm.group(1)}]] is Summoned'); return
    mm = re.match(r'You discarded (\w+) \((.+)\)', t)
    if mm: used.add(mm.group(2)); sub(f'discard [[{mm.group(2)}]]'); return
    mm = re.match(r'You tribute (\w+) \((.+)\)\.', t)
    if mm:
        if mm.group(1).startswith('h'): used.add(mm.group(2))
        sub(f'Tribute [[{mm.group(2)}]]'); return
    mm = re.match(r'Your card (\w+) \((.+)\) was banished\.', t)
    if mm:
        w = where(mm.group(1)); sub(f'[[{mm.group(2)}]] banished' + (f' from {w}' if w != 'field' else ''))
        if w == 'hand': used.add(mm.group(2))
        return
    mm = re.match(r'Your card (\w+) \((.+)\) was sent to the graveyard\.', t)
    if mm:
        w = where(mm.group(1))
        if w == 'hand': used.add(mm.group(2))
        if w in ('Deck', 'hand', 'Extra Deck'): sub(f'[[{mm.group(2)}]] sent to GY from {w}')
        return
    mm = re.match(r'Card (\w+) \((.+)\) destroyed\.', t)
    if mm: sub(f'[[{mm.group(2)}]] destroyed'); return
    mm = re.match(r'Your card (\w+) \((.+)\) returned to your deck\.', t)
    if mm:
        if mm.group(1).startswith('h'): used.add(mm.group(2))
        sub(f'[[{mm.group(2)}]] shuffled into the Deck'); return
    mm = re.match(r'Your card (\w+) \((.+)\) returned to (?:the|your) extra deck', t, re.I)
    if mm: sub(f'[[{mm.group(2)}]] goes to the Extra Deck'); return
    mm = re.match(r'You set (.+) \((\w+)\) in face-down position\.', t)
    if mm: sub(f'Set [[{mm.group(1)}]]'); return
    mm = re.match(r'Agent targets (\w+) \((.+)\)', t)
    if mm: sub(f'target [[{mm.group(2)}]]'); return
deck = [int(x) for x in open(os.environ.get('DECK', RT + '/run/decks/final-br.ydk')).read().split('#extra')[0].split() if x.isdigit()]
NMS = set(NM.values())
if __name__ == '__main__':
    for l in open(sys.argv[1]):
        r = json.loads(l)
        if r['i'] != int(sys.argv[2]): continue
        acts, used, dp = parse(r)
        print([NM[c] for c in r['h']]); print('used', used); print('deckpick', dict(dp))
        for i, (a, s, f) in enumerate(acts): print(i + 1, a); [print('     -', x) for x in s]; print('     field:', f)
        print({k: [NM[c] for c in v] for k, v in r['board'].items()})
