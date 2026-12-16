# Follows every card on ROLAD's field through one game's engine log, zone by zone.
# m1-m5 = Main Monster Zones left to right, m6 / m7 = left / right Extra Monster Zone, s1-s5 = Spell/Trap Zones (s1 and s5 are also the
# Pendulum Zones), s6 = Field Zone.
import re
ON = re.compile(r'[ms]\d$')
PLACE = re.compile(r'Player 0 chose "(\w+)" in \[(\{place=.*)\]$')
SUMMON = re.compile(r'(?:You special|You|You flip|Agent) summoning (.+) \([^()]*\) in (face-\w+) ')
SET = re.compile(r'You set (.+) \((\w+)\) in face-down')
FLIP = re.compile(r'The position of card (\w+) \(.+\) changed from face-down .*to face-up')
BACK = re.compile(r'Your (?:banished )?card \w+ \((.+)\) returns (?:from the graveyard )?to the field at (\w+)\.')
ACT = re.compile(r'Activating (\w+) \((.+)\)$')
EQUIP = re.compile(r'(.+) \((\w+)\) equipped to (.+) \((\w+)\)\.')
GONE = re.compile(r'(?:Your card|Card) (\w+) \((.+)\) (was sent to the graveyard|was banished|destroyed|returned to hand|returned to your deck|returned to your extra deck)\.$')
FROMGY = re.compile(r'You discarded (\w+) \((.+)\)$')   # also printed when an effect places a card straight into a Spell/Trap Zone
TRIB = re.compile(r'You tribute (\w+) \((.+)\)\.$')
REF = [re.compile(r'\d+: On ([ms]\d), Activate Trigger Effect of (.+)\?$'), re.compile(r'\d+: (?:Activate )?(.+?) ?\(([ms]\d)\)')]


class Field:
    def __init__(self, arrows=None, extra=None):
        self.z = {}; self.place = None; self.err = []; self.back = None; self.act = {}; self.offer = None; self.down = set()
        self.arrows = arrows or {}     # Link Monster name -> Link arrow bits
        self.extra = extra or {}       # name -> 'link' or 'pend' : needs a linked or Extra Monster Zone when Summoned from the Extra Deck
    def linked(self):
        """Main Monster Zones a Link arrow points to"""
        out = set()
        for p, n in self.z.items():
            a = self.arrows.get(n, 0)
            if p[0] != 'm' or not a: continue
            k = int(p[1])
            if k <= 5: out |= {f'm{q}' for q, b in ((k - 1, 8), (k + 1, 32)) if a & b and 1 <= q <= 5}
            else:
                c = 2 if k == 6 else 4; out |= {f'm{c + d}' for d, b in ((-1, 1), (0, 2), (1, 4)) if a & b}
        return out
    def bad(self, kind, *a): self.err.append((kind, *a))
    def put(self, zone, name, why):
        if zone in self.z: self.bad('zone taken', why, zone, name, self.z[zone])
        self.z[zone] = name; self.down.discard(zone)
    def take(self, zone, name, why):
        if self.z.get(zone) == name: del self.z[zone]; return True
        self.bad('not there', why, zone, name, self.z.get(zone)); return False
    def line(self, x):
        """Feed one log line. Returns what changed on the field: ('in', name, zone, how) / ('out', name, zone, how) or None."""
        z = self.z
        if x.startswith('Player 0 chose'):
            m = PLACE.match(x)
            if m:
                offer = set(re.findall(r'place=(\w+)', m.group(2))); self.place = m.group(1)
                for p in offer & set(z): self.bad('offered but taken', p, z[p])
                self.offer = offer; self.freem = {f'm{k}' for k in range(1, 6)} - set(z); self.linkm = self.linked() & self.freem; k = m.group(1)[0]; free = {k + str(n) for n in range(1, 6)} - set(z)
                if k == 's' and not (offer == {'s6'} or offer == free & {'s1', 's5'} or offer == free): self.bad('Spell/Trap Zones differ', tuple(sorted(offer)), tuple(sorted(free)))
            return None
        t = x[2:]
        if x[:2] != '0 ': return None
        if t[:1].isdigit():
            m = REF[0].match(t)
            zone, name = (m.group(1), m.group(2)) if m else (None, None)
            if not m:
                m = REF[1].match(t)
                if m: name, zone = m.groups()
            if zone and z.get(zone) != name: self.bad('menu says', zone, name, z.get(zone))
            return None
        m = SUMMON.match(t)
        if m:
            n = m.group(1); zone = self.back if self.back and z.get(self.back) == n else None
            how = m.group(2)
            if self.offer and next(iter(self.offer))[0] == 'm' and (self.back or self.place):
                offer, free, linked = self.offer, self.freem, self.linkm; main = {p for p in offer if p < 'm6'}
                if main != free and main != linked:      # the engine offers every free zone, or only the linked ones (Extra Deck)
                    self.bad('Monster Zones differ', n, tuple(sorted(offer)), 'free', tuple(sorted(free)), 'linked', tuple(sorted(linked)))
                self.offer = None
            if zone is None:
                zone = self.place
                if zone is None or zone[0] != 'm': self.bad('no zone for summon', n, zone); return None
                self.put(zone, n, 'summon')
            self.place = self.back = None
            return ('in', n, zone, how)
        m = FLIP.match(t)
        if m: self.down.discard(m.group(1)); return None
        m = BACK.match(t)
        if m:
            self.put(m.group(2), m.group(1), 'return'); self.back = m.group(2); self.place = None
            return None if m.group(2)[0] == 'm' else ('in', m.group(1), m.group(2), 'placed from ' + ('r' if 'banished' in t else 'g'))
        m = SET.match(t)
        if m: self.put(m.group(2), m.group(1), 'set'); self.down.add(m.group(2)); self.place = None; return ('in', m.group(1), m.group(2), 'set')
        m = ACT.match(t)
        if m:
            zone, n = m.groups(); self.act[n] = zone
            if ON.match(zone) and z.get(zone) != n:
                if zone[0] == 's': self.put(zone, n, 'activate'); self.place = None; return ('in', n, zone, 'activate')
                self.bad('activates from', zone, n, z.get(zone))
            return None
        m = EQUIP.match(t)
        if m:
            n, zone, to, at = m.groups()
            if z.get(at) != to: self.bad('equip target', at, to, z.get(at))
            if z.get(zone) != n:
                a = self.act.get(n)
                if a and a[0] == 'm' and z.get(a) == n: del z[a]      # it equips itself from its Monster Zone
                self.put(zone, n, 'equip'); self.place = None; return ('in', n, zone, 'equip', to)
            return None
        m = FROMGY.match(t)
        if m:
            if self.place and self.place[0] == 's':
                zone = self.place; self.place = None; self.put(zone, m.group(2), 'placed'); return ('in', m.group(2), zone, 'placed from ' + m.group(1)[0])
            return None
        m = TRIB.match(t)
        if m:
            zone, n = m.groups()
            if ON.match(zone) and self.take(zone, n, 'tribute'): return ('out', n, zone, 'tribute')
            return None
        m = GONE.match(t)
        if m:
            zone, n, how = m.groups()
            if ON.match(zone) and self.take(zone, n, how): return ('out', n, zone, how)
        return None
    def state(self): return {p: (n, p in self.down) for p, n in self.z.items()}
    def side(self, k): return sorted(n for p, n in self.z.items() if p[0] == k)
