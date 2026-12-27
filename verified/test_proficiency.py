"""Fast tests for the proficiency gate with synthetic fixtures."""
import unittest
from collections import Counter
import proficiency_rules as rules
from proficiency_rules import dm


def sample(p,arm):
    history=[]
    for n in (10000,20000,30000):
        history.append(dict(games=n,weights=f"{p}-{arm}-{n}",panel="common",
                            overall=[0,1]*1000,elf=[0,1]*500,first=[0,1]*250))
    confirms=dict(history[-1],panel="fresh",weak_overall=[0]*2000,weak_elf=[0]*1000,
                  cards={k:dict(offers=100,used=35,changed=100,alt_gains=1,alt_losses=2)
                         for k in rules.requirements(arm)})
    return dict(arm=arm,parent=p,history=history,confirmation=confirms,shared_games=rules.SHARED)


class Checks(unittest.TestCase):
    def test_equal_rotation(self):
        sets=[rules.shared_slots(b) for b in range(5)]
        for row in sets:
            self.assertEqual(Counter(row),dict.fromkeys(dm.ADDS,4))
        for same_slot in zip(*sets):
            self.assertEqual(set(same_slot),set(dm.ADDS))

    def test_lock(self):
        data={(p,k):sample(p,k) for p in rules.PARENTS for k in dm.ARMS}
        self.assertTrue(rules.eligible(data))
        data.pop((70,"N"))
        with self.assertRaises(ValueError):
            rules.eligible(data)

    def test_early_or_duplicate(self):
        h=sample(70,"A")["history"]
        self.assertFalse(rules.stable(h[:2]))
        h[0]["games"]=400
        self.assertFalse(rules.stable(h))
        h[0]["games"]=10000
        h[0]["weights"]=h[1]["weights"]
        with self.assertRaises(ValueError):
            rules.stable(h)

    def test_still_improving_or_regressing(self):
        for value in (0,1):
            h=sample(70,"D")["history"]
            h[2]["elf"]=[value]*1000
            self.assertFalse(rules.stable(h))

    def test_flat_but_weak(self):
        r=sample(70,"C")
        r["confirmation"]["weak_elf"]=r["history"][-1]["elf"]
        self.assertFalse(rules.passes("C",r["history"],r["confirmation"]))

    def test_card_failures(self):
        for key,value in (("used",0),("offers",95),("changed",40),("alt_gains",20)):
            r=sample(116,"E")
            r["confirmation"]["cards"][str(dm.DROPLET)+"-follow"][key]=value
            self.assertFalse(rules.passes("E",r["history"],r["confirmation"]))

    def test_missing_breaker(self):
        r=sample(116,"D")
        del r["confirmation"]["cards"][str(dm.GOLEM)+"-timing"]
        self.assertFalse(rules.passes("D",r["history"],r["confirmation"]))

    def test_missing_checkpoint(self):
        h=sample(70,"B")["history"]
        h[2]["games"]=50000
        with self.assertRaises(ValueError):
            rules.stable(h)

    def test_confirmation_drift(self):
        r=sample(116,"A")
        r["confirmation"]["panel"]="common"
        self.assertFalse(rules.passes("A",r["history"],r["confirmation"]))
        r["confirmation"]["panel"]="fresh"
        r["confirmation"]["weights"]="other"
        self.assertFalse(rules.passes("A",r["history"],r["confirmation"]))


if __name__=="__main__":
    unittest.main()
