# Sharded packer for the full hand helper (README-CLAUDE-CODE.md, steps 4-6).
# usage: packall.py HANDS.jsonl SITE_DIR MISSING.txt LINES_DIR [procs]      (env RT = runtime folder with the deck and cards.cdb)
#   LINES_DIR is searched for lines_*.jsonl.gz / lines_*.jsonl. One record per hand index is kept (the first ok one).
# Writes SITE_DIR/data/
#   base.json         cards, kinds, deck copies, model-independent counts, file layout
#   hands.json        array of base64 texts, 1024 hands each; 3 bytes per hand, in hand-index order: line id (19 bits) << 5 | mask of the sorted hand's cards left in hand;
#                     0xFFFFFF = no line yet
#   strings.json      step texts ([[Card Name]] marks a card chip)
#   steps/NNN.json    step id -> [[field changes], head string id, sub string id, ...] (commonest steps first)
#   lines/NNN.json    the lines in id order, one base64 text each; a line = 4 lists: step ids, end monsters, end Spell/Trap + Pendulum, cards added to hand and
#                     kept. A list = count, then items; every number is a base-128 varint (low 7 bits first); cards = index in base.json 'order'
#   stats.json        draw-weighted guide numbers
#   old.json          only with env OLD: base64 bit map (bit i & 7 of byte i >> 3 = hand i), hands that still show the older model's line
# env OLD = LINES_DIR of an older model: used only for hands that have no ok record in LINES_DIR
# env CACHE = folder for the parsed records, so that the next pack reads only new files; env PACE = seconds of rest per second of parsing (other work on the PC comes first)
# and MISSING.txt = hand indices without an ok record.
import sys, os, re, base64, json, gzip, glob, sqlite3, time, pickle, collections, multiprocessing as mp
from math import comb
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LINES_PER_FILE, STEPS_PER_FILE, NOLINE = 6144, 8192, 0xFFFFFF
MEDICLIUS = 4063756


ZONES = ['m1', 'm2', 'm3', 'm4', 'm5', 'm6', 'm7', 's1', 's2', 's3', 's4', 's5', 's6']
DECKNAMES = {}
def init(d): DECKNAMES.update(d)


def varint(n):
    b = bytearray()
    while n > 127: b.append(n & 127 | 128); n >>= 7
    b.append(n); return bytes(b)


def left_mask(hand, final):
    """hand (sorted) and end-of-turn hand -> (mask of hand positions still in hand, cards in the end hand that are not from the opening hand)"""
    rest = collections.Counter(final); mask = 0
    for p, c in enumerate(hand):
        if rest[c] > 0: rest[c] -= 1; mask |= 1 << p
    return mask, sorted(rest.elements())


IGNORE = re.compile(r"(The position of card |Entering |Select |Sort |Agent targets |Activating |You shuffled |Bob shows you |\d+: |Waiting |Your card \w+ \(.+\) returns from the \w+ to the field)")


def final_board(r, ids):
    """runb.py saves the board before the AI's last decision. Apply what the log shows after it, up to the opponent's turn.
    Returns (board, names discarded in the End Phase, log lines this function does not know, changed?)"""
    L = r['log']; b = r.get('board'); unknown = []
    start = max((k for k, x in enumerate(L) if x.startswith('### P0')), default=-1)
    if start < 0: b = {'hand': list(r['h'])}; start = next(k for k, x in enumerate(L) if 'Entering main1' in x)   # nothing to decide: the engine ended the turn itself
    end = next((k for k, x in enumerate(L) if k > start and "Bob's turn" in x), None)
    if end is None: return None, [], ['no end of turn'], False
    z = {'h': list(b.get('hand', [])), 'm': list(b.get('mz', [])), 's': list(b.get('sz', []))}; before = json.dumps(z)
    def drop(zone, name):
        for k, c in enumerate(z.get(zone, [])):
            if ids[1][c] == name: z[zone].pop(k); return True
        if zone in z: unknown.append(f'{name} was not in {zone}')
    def from_hand(name, upto):      # did the AI last pick this card from its hand?
        menu = []; src = None; nxt = 0
        for x in L[:upto]:
            m = re.match(r'0 (\d+): (.*)', x)
            if m: menu = [m.group(2)] if m.group(1) == '1' else menu + [m.group(2)]; continue
            if x.startswith('### P0'): nxt = int(x.split()[2]); continue
            m = re.match(r'Player 0 chose "(.*?)" in', x)
            if m:
                if nxt < len(menu) and name in menu[nxt] and re.fullmatch(r'[hgrxms]?\d+', m.group(1)): src = m.group(1)
                nxt = 0
        return bool(src) and src[0] == 'h'
    placed = None
    for k in range(start + 1, end):
        x = L[k]
        m = re.match(r'Player 0 chose "(s\d)" in \[\{place=', x)
        if m: placed = m.group(1)
        if x.startswith('Player 0 chose') or x.startswith('### P0'): continue
        t = x[2:]
        m = re.match(r'Drew (\d+) cards:', t)
        if m: z['h'] += [ids[0][re.sub(r'^0 \d+: ', '', y)] for y in L[k + 1:k + 1 + int(m.group(1))]]; continue
        m = re.match(r'Activating (s\d) \((.+)\)$', t)
        if m and m.group(1) == placed: placed = None; drop('h', m.group(2)); z['s'].append(ids[0][m.group(2)]); continue   # activated from the hand
        m = re.match(r'You discarded h\d+ \((.+)\)$', t)
        if m: drop('h', m.group(1)); continue
        m = re.match(r'(?:You special|Agent) summoning (.+) \([^()]*\) in face-', t)
        if m:
            if t.startswith('Agent') or from_hand(m.group(1), k): drop('h', m.group(1))
            z['m'].append(ids[0][m.group(1)]); continue
        m = re.match(r'You set (.+) \(([sm])\d+\) in face-down', t)
        if m:
            placed = None
            if from_hand(m.group(1), k): drop('h', m.group(1))
            z[m.group(2)].append(ids[0][m.group(1)]); continue
        m = re.match(r'(?:Your card|Card) ([a-z]*)\d+ \((.+)\) (was sent to the graveyard|was banished|returned to hand)\.$', t)
        if m:
            if m.group(1): drop(m.group(1)[-1], m.group(2))
            if m.group(3) == 'returned to hand': z['h'].append(ids[0][m.group(2)])
            continue
        m = re.match(r'(.+) \(s\d\) equipped to ', t)
        if m and placed:      # a Link Monster that equips itself moves from its Monster Zone to a Spell/Trap Zone
            placed = None
            if ids[0][m.group(1)] in z['m']: drop('m', m.group(1)); z['s'].append(ids[0][m.group(1)]); continue
        if not IGNORE.match(t): unknown.append(re.sub(r'\(.*?\)', '()', t))
    ep = max((k for k, x in enumerate(L[:end]) if 'Entering end phase' in x), default=end)
    late = [m.group(1) for x in L[ep:end] for m in [re.match(r'0 You discarded h\d+ \((.+)\)$', x)] if m]
    return {'hand': z['h'], 'mz': z['m'], 'sz': z['s']}, late, unknown, json.dumps(z) != before


def work(path):
    cache = os.environ.get('CACHE'); pk = cache and f"{cache}/{re.sub(r'[^A-Za-z0-9]+', '_', path)[-120:]}_{os.path.getsize(path)}.pickle"
    if pk and os.path.exists(pk): return pickle.load(open(pk, 'rb'))
    r = read(path)
    if pk: pickle.dump(r, open(pk + '.part', 'wb'), 4); os.replace(pk + '.part', pk)
    return r


PACE = float(os.environ.get('PACE', 0)); T = [0.0]
def rest():
    if PACE and time.perf_counter() - T[0] > .1:
        if T[0]: time.sleep(min(.1 * PACE, 2))
        T[0] = time.perf_counter()


def read(path):
    from parse import parse, clean, NM
    out, bad, unk = [], [], collections.Counter()
    byname = {n: i for i, n in NM.items()}; byname.update(DECKNAMES)
    op = gzip.open if path.endswith('.gz') else open
    try:
        with op(path, 'rt', errors='replace') as f:
            for l in f:
                rest()
                try: r = json.loads(l); r['log'] = clean(r['log'])
                except Exception: continue
                if not r.get('ok') or not (r.get('board') or r.get('n') == 0): bad.append(r['i']); continue
                b, late, u, ch = final_board(r, (byname, NM)); unk.update(u); unk['(boards corrected)'] += ch
                if b is None: bad.append(r['i']); continue
                acts, used, _ = parse(r); F = parse.last_field
                # the tracked field must be the engine's board, and no zone may have held two cards
                if F.err: unk['FIELD PROBLEM'] += 1; print('FIELD PROBLEM', r['i'], F.err[:2], flush=True)
                if r.get('board') and parse.at_last != tuple(sorted(NM[c] for c in r['board'].get(k, [])) for k in ('mz', 'sz')): unk['FIELD DIFFERS FROM SNAPSHOT'] += 1; print('SNAPSHOT', r['i'], flush=True)
                for a, k in (('m', 'mz'), ('s', 'sz')):
                    if F.side(a) != sorted(NM[c] for c in b[k]): unk['FIELD DIFFERS FROM BOARD'] += 1; print('BOARD', r['i'], k, flush=True)
                h = sorted(r['h']); mask, added = left_mask(h, b.get('hand', []))
                kept = mask      # for the opener numbers: a card discarded for hand size was not used
                for n in late:
                    for p, c in enumerate(h):
                        if not kept >> p & 1 and NM[c] == n: kept |= 1 << p; break
                out.append((r['i'], h, mask, kept, tuple((tuple((ZONES.index(p), *(v or (None, False))) for p, v in f.items()), a, *s) for a, s, f in acts), tuple(b.get('mz', [])), tuple(b.get('sz', [])), tuple(added), tuple(sorted(used))))
    except EOFError: pass
    return path, out, bad, unk


def main():
    from parse import NM, ARROWS
    hands_f, site, missing_f, lines_dir = sys.argv[1:5]; procs = int(sys.argv[5]) if len(sys.argv) > 5 else 4
    rt = os.environ['RT']; deckf = os.environ.get('DECK', rt + '/run/decks/final-br.ydk')
    con = sqlite3.connect(os.environ.get('CDB', rt + '/ygo-agent/assets/locale/en/cards.cdb'))
    TY = dict(con.execute('select id,type from datas'))
    txt = open(deckf).read().split('#extra')
    deck = [int(x) for x in txt[0].split() if x.isdigit()]; extra = [int(x) for x in txt[1].split('!side')[0].split() if x.isdigit()]
    cnt = collections.Counter(deck)
    H = {}
    for l in open(hands_f): r = json.loads(l); H[r['i']] = sorted(r['h'])
    N = len(H); assert set(H) == set(range(N))
    tot = comb(len(deck), 5)
    def weight(h):
        w = 1
        for c, k in collections.Counter(h).items(): w *= comb(cnt[c], k)
        return w
    assert sum(weight(h) for h in H.values()) == tot

    SL, SI, STL, STI, LL, LI = [], {}, [], {}, [], {}
    def ident(x, table, idx):
        if x not in idx: idx[x] = len(table); table.append(x)
        return idx[x]
    hl = [NOLINE] * N; keep = bytearray(N); unknown = collections.Counter(); meta = {}; bad = collections.Counter(); usedmiss = 0
    find = lambda d: sorted(glob.glob(d + '/**/lines_*.jsonl.gz', recursive=True) + glob.glob(d + '/**/lines_*.jsonl', recursive=True))
    files = find(lines_dir); new = set(files); files += find(os.environ['OLD']) if os.environ.get('OLD') else []; old = set()
    with mp.Pool(procs, init, ({NM[c]: c for c in deck + extra},)) as pool:
        for path, out, b, u in pool.imap(work, files):
            if path in new: bad.update(b)
            unknown.update(u)
            for i, h, mask, kept, steps, mz, sz, added, used in out:
                assert h == H[i], (path, i)
                if hl[i] != NOLINE: continue
                st = tuple(ident((s[0], *(ident(t, SL, SI) for t in s[1:])), STL, STI) for s in steps)
                lid = ident((st, mz, sz, added), LL, LI)
                assert lid < 1 << 19
                hl[i] = lid << 5 | mask; keep[i] = kept
                if path not in new: old.add(i)
                # the mask against the engine log: a card no longer in hand should have been seen leaving it
                if any(not mask >> p & 1 and NM[c] not in used for p, c in enumerate(h)): usedmiss += 1
            print(os.path.basename(path), len(out), 'ok', len(b), 'not ok | hands', sum(1 for v in hl if v != NOLINE), 'lines', len(LL), 'steps', len(STL), 'strings', len(SL), flush=True)
    assert not any(k.startswith('FIELD') for k in unknown), unknown
    miss = [i for i in range(N) if hl[i] == NOLINE]
    todo = sorted(old.union(miss))      # still to play with the new model
    open(missing_f, 'w', newline='\n').write('\n'.join(map(str, todo)) + ('\n' if todo else ''))

    data = site + '/data'
    for d in ('/lines', '/steps'):
        os.makedirs(data + d, exist_ok=True)
        for f in glob.glob(data + d + '/*'): os.remove(f)
    # commonest strings and steps first: small numbers, and most lines need only the first step files
    def by_use(table, uses):
        order = sorted(range(len(table)), key=lambda k: -uses[k]); new = [0] * len(table)
        for a, b in enumerate(order): new[b] = a
        return [table[k] for k in order], new
    STL, new = by_use(STL, collections.Counter(s for l in LL for s in l[0])); LL = [(tuple(new[s] for s in l[0]), *l[1:]) for l in LL]
    SL, new = by_use(SL, collections.Counter(t for s in STL for t in s[1:])); STL = [(s[0], *(new[t] for t in s[1:])) for s in STL]
    order = sorted({c for l in LL for part in l[1:] for c in part}); CI = {c: k for k, c in enumerate(order)}
    # field change = zone number * 256 + 128 if face-down + card index in 'order' + 1 (0 = the zone is now empty)
    n2c = {n: i for i, n in NM.items()}; n2c.update({NM[c]: c for c in deck + extra})
    for s in STL:
        for _, n, _ in s[0]:
            if n and n2c[n] not in CI: CI[n2c[n]] = len(order); order.append(n2c[n])
    assert len(order) < 127
    STL = [([z << 8 | d << 7 | (CI[n2c[n]] + 1 if n else 0) for z, n, d in s[0]], *s[1:]) for s in STL]
    lst = lambda a: varint(len(a)) + b''.join(map(varint, a))
    enc = lambda l: lst(l[0]) + b''.join(lst([CI[c] for c in part]) for part in l[1:])
    b64 = lambda b: base64.b64encode(b).decode()
    dump = lambda name, o: open(f'{data}/{name}', 'w', encoding='utf-8', newline='\n').write(o if isinstance(o, str) else json.dumps(o, separators=(',', ':'), ensure_ascii=False))
    rows = lambda a: '[\n' + ',\n'.join(json.dumps(x, separators=(',', ':'), ensure_ascii=False) for x in a) + '\n]\n'
    dump('hands.json', rows([b64(b''.join(v.to_bytes(3, 'little') for v in hl[k:k + 1024])) for k in range(0, N, 1024)]))
    for k in range(0, len(STL), STEPS_PER_FILE): dump(f'steps/{k // STEPS_PER_FILE:03d}.json', rows(STL[k:k + STEPS_PER_FILE]))
    for k in range(0, len(LL), LINES_PER_FILE): dump(f'lines/{k // LINES_PER_FILE:03d}.json', rows([b64(enc(l)) for l in LL[k:k + LINES_PER_FILE]]))
    dump('strings.json', rows(SL))
    if old:
        bits = bytearray((N + 7) // 8)
        for i in old: bits[i >> 3] |= 1 << (i & 7)
        dump('old.json', json.dumps(b64(bytes(bits))) + '\n')

    def kind(c):
        t = TY.get(c, 0)
        if t & 0x4000000: return 'link'
        if t & 0x1000000: return 'pen'
        if t & 0x80 and t & 1: return 'rit'
        if t & (0x40 | 0x2000 | 0x800000): return 'ext'
        if t & 2: return 'spell'
        if t & 4: return 'trap'
        return 'eff'
    ids = set(deck + extra)
    for l in LL: ids.update(l[1] + l[2] + l[3])
    byname = {}
    for i, n in NM.items(): byname.setdefault(n, i)
    for c in ids: byname[NM[c]] = c
    for t in SL: ids.update(byname[n] for n in re.findall(r'\[\[(.+?)\]\]', t) if n in byname)
    covered = N - len(miss)
    failed = sum(1 for i in miss if bad[i] >= 2)
    dump('base.json', dict(hands=N, covered=covered, old=len(old), failed=failed, partial=len(miss) > failed, lines=len(LL), linesPerFile=LINES_PER_FILE, stepsPerFile=STEPS_PER_FILE,
         order=order, arrows={str(c): ARROWS[NM[c]] for c in order if NM[c] in ARROWS}, deck={str(c): n for c, n in sorted(cnt.items())}, cards={str(c): [NM[c], kind(c)] for c in sorted(ids)}))

    # ---- guide numbers: every hand weighted by how often it is drawn ----
    W = tot_mon = tot_board = med = six = le3 = 0
    boards = collections.Counter(); bex = {}; mons = collections.Counter(); weak = []
    per = {c: collections.Counter() for c in cnt}; alls = collections.Counter(); endm = collections.Counter()
    for i in range(N):
        if hl[i] == NOLINE: continue
        h = H[i]; w = weight(h); mask = keep[i]; _, mz, sz, _ = LL[hl[i] >> 5]
        m = len(mz); t = m + len(sz); md = MEDICLIUS in mz
        for c in set(mz): endm[c] += w
        W += w; tot_mon += w * m; tot_board += w * t; med += w * md; six += w * (m >= 6); mons[m] += w
        key = (tuple(sorted(mz)), tuple(sorted(sz))); boards[key] += w
        if key not in bex or w > bex[key][0]: bex[key] = (w, i)
        if m <= 3: le3 += w; weak.append((w, -m, i))
        for c in set(h):
            p = per[c]; p['w'] += w; p['mon'] += w * m; p['tot'] += w * t; p['med'] += w * md; p['six'] += w * (m >= 6); p['le3'] += w * (m <= 3)
            p['used'] += w * any(x == c and not mask >> q & 1 for q, x in enumerate(h))
    r = lambda a, b, d=4: round(a / b, d) if b else None
    openers = []
    for c, p in per.items():
        o = W - p['w']
        openers.append(dict(c=c, open=r(p['w'], W), used=r(p['used'], p['w']), mon=r(p['mon'], p['w'], 3), monNo=r(tot_mon - p['mon'], o, 3), tot=r(p['tot'], p['w'], 3), totNo=r(tot_board - p['tot'], o, 3),
            med=r(p['med'], p['w']), medNo=r(med - p['med'], o), six=r(p['six'], p['w']), sixNo=r(six - p['six'], o), le3=r(p['le3'], p['w'])))
    weak.sort(reverse=True)
    stats = dict(hands=covered, drawShare=r(W, tot), monsters=r(tot_mon, W, 3), board=r(tot_board, W, 3), mediclius=r(med, W), six=r(six, W), le3=r(le3, W, 5), le3Hands=len(weak),
        dist={str(k): r(v, W, 5) for k, v in sorted(mons.items())}, distinctBoards=len(boards), endMonsters=[[c, r(v, W)] for c, v in endm.most_common(12)],
        boards=[dict(mz=k[0], sz=k[1], p=r(v, W, 5), hand=H[bex[k][1]]) for k, v in boards.most_common(10)],
        weak=[dict(hand=H[i], mon=-m, p=r(w, tot, 8)) for w, m, i in weak[:8]], openers=sorted(openers, key=lambda o: -(o['mon'] - (o['monNo'] or 0))))
    dump('stats.json', stats)
    print('after the last decision:', dict(unknown))
    sizes = [(os.path.getsize(p), p) for p in glob.glob(site + '/**/*', recursive=True) if os.path.isfile(p)]
    print(f'{covered}/{N} hands, {len(old)} with the older line, {len(miss)} missing, {len(bad)} with a failed run, {len(LL)} lines, {len(STL)} steps, {len(SL)} strings; hands whose used cards the log does not show: {usedmiss}')
    print(f'{len(sizes)} files, {sum(s for s, _ in sizes) / 1e6:.1f} MB, biggest {max(sizes)[0] / 1e6:.2f} MB')
    print({k: v for k, v in stats.items() if not isinstance(v, (list, dict))})


if __name__ == '__main__': main()
