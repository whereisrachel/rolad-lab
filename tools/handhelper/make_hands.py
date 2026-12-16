# Every distinct 5-card opening hand of the deck, in a fixed random order (so a partial run is a random sample).
# usage: make_hands.py DECK.ydk OUT.jsonl      -> lines {"i": index, "h": [5 passcodes], "s": duel seed}
import sys, json, random, collections
deck = [int(x) for x in open(sys.argv[1]).read().split('#extra')[0].split() if x.isdigit()]
cnt = collections.Counter(deck); cards = sorted(cnt); hands = []
def rec(i, left, cur):
    if left == 0: hands.append(list(cur)); return
    if i == len(cards): return
    for k in range(min(cnt[cards[i]], left), -1, -1): rec(i + 1, left - k, cur + [cards[i]] * k)
rec(0, 5, [])
random.seed(20261215); order = list(range(len(hands))); random.shuffle(order)
with open(sys.argv[2], 'w') as f:
    for i in order: f.write(json.dumps(dict(i=i, h=hands[i], s=1000 + i)) + '\n')
print(len(deck), 'cards,', len(cards), 'distinct,', len(hands), 'hands')
