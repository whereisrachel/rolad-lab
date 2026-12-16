# Turns the engine's log lines of one runb.py record into readable steps (from the Dec 13 hand helper build).
# env: CDB = cards.cdb (default rt/ygo-agent/assets/locale/en/cards.cdb), DECK = final-br.ydk
# usage (check one hand): parse.py OUT.jsonl <i>
import json, re, sys, os, sqlite3, collections
RT = os.environ.get('RT', '/tmp/rtcur')
con = sqlite3.connect(os.environ.get('CDB', RT + '/ygo-agent/assets/locale/en/cards.cdb'))
NM = {i: n for i, n in con.execute('select id,name from texts')}
LOCN = {'h': 'hand', 'g': 'GY', 'm': 'field', 's': 'Spell/Trap Zone', 'x': 'Extra Deck', 'r': 'banishment', 'p': 'Pendulum Zone', 'f': 'Field Zone'}
def where(spec):
    if spec.isdigit(): return 'Deck'
    mm = re.match(r'([a-z]+)\d+', spec)
    return LOCN.get(mm.group(1)[-1], spec) if mm else spec
def card_spec(s):
    mm = re.match(r'^(.*?)\s?\((\w+)\)$', s.strip())
    return (mm.group(1).strip(), mm.group(2)) if mm else (s.strip(), None)
def parse(rec):
    L = rec['log']; menu = []; prompt = ''; acts = []; cur = None; used = set(); deckpick = collections.Counter()
    def new(t): nonlocal cur; cur = [t, []]; acts.append(cur)
    def sub(t):
        if cur is None: new('Start of turn')
        if not cur[1] or cur[1][-1] != t: cur[1].append(t)
    for l in L:
        if l.startswith('Player 0 chose'):
            if not pend_marker[0] and menu:   # forced single choice
                choose(0, menu, prompt, sub, new, used, deckpick)
            pend_marker[0] = False; continue
        if l.startswith('### P0'):
            pend_marker[0] = True
            choose(int(l.split()[2]), menu, prompt, sub, new, used, deckpick); continue
        t = l[2:]
        mm = re.match(r'(\d+): (.*)', t)
        if mm:
            if mm.group(1) == '1': menu = []
            menu.append(mm.group(2)); continue
        if t.startswith('Select') or t.endswith(':'): prompt = t; menu = []; continue
        ev(t, sub, used, deckpick)
    return [tidy(a) for a in acts], used, deckpick
NAME = lambda t: (re.search(r'\[\[(.+?)\]\]', t) or [None, None])[1]
def tidy(a):
    head, subs = a; hn = NAME(head); out = []
    summon_act = head.startswith('Special Summon') or 'Link Summon' in head
    for t in subs:
        n = NAME(t); p = out[-1] if out else ''
        pm = re.match(r'pick \[\[(.+?)\]\] \((.+)\)$', p) if p else None
        if pm and pm.group(1) == n:
            src = pm.group(2)
            if t.endswith('added to hand'): out[-1] = f'add [[{n}]] from the {src} to your hand'; continue
            if t.endswith('added to hand from GY'): out[-1] = f'return [[{n}]] from the GY to your hand'; continue
            if t.endswith('is Summoned') and src in ('Deck', 'Extra Deck', 'GY', 'hand'): out[-1] = f'Special Summon [[{n}]] from the {src}'; continue
            if t.startswith('Set '): out[-1] = f'Set [[{n}]] from the {src}'; continue
            if t.startswith('target '): out[-1] = f'target [[{n}]]'; continue
            if t.startswith('discard ') or t.startswith('Tribute '): out[-1] = t; continue
            if t.endswith('shuffled into the Deck'): out[-1] = f'shuffle [[{n}]] from your {src} into the Deck'; continue
            if t.endswith('banished from GY') or t.endswith('banished'): out[-1] = f'banish [[{n}]] from the {src}'; continue
        if t.endswith('is Summoned') and n == hn and (head.startswith('Normal Summon') or head.startswith('Special Summon')): continue
        out.append(t)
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
    for t in fin:
        if len(m2) >= 2 and re.match(r'choose: (Add to hand|Special Summon)$', m2[-1]) and NAME(m2[-2]) == NAME(t) and m2[-2].startswith('choose [['):
            src = re.search(r'from the (.+)$', m2[-2]); src = src.group(1) if src else 'field'; n = NAME(t)
            if t.endswith('added to hand'): m2[-2:] = [f'add [[{n}]] from the {src} to your hand']; continue
            if t.endswith('is Summoned'): m2[-2:] = [f'Special Summon [[{n}]] from the {src}']; continue
        m2.append(t)
    fin = m2
    # drop a following "X is Summoned" after "Summon X from the Extra Deck"
    res = []
    for t in fin:
        if res and t.endswith('is Summoned') and NAME(res[-1]) == NAME(t) and 'Summon' in res[-1]: continue
        res.append(t)
    return [head, res]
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
        for i, (a, s) in enumerate(acts): print(i + 1, a); [print('     -', x) for x in s]
        print({k: [NM[c] for c in v] for k, v in r['board'].items()})
