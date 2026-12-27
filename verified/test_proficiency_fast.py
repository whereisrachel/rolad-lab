import unittest
from unittest.mock import Mock
import random
import proficiency_fast as fast
from test_proficiency import sample,rules


class Tests(unittest.TestCase):
    def setUp(self):
        d=sample(70,"D")
        self.history=d["history"]
        self.result=d["confirmation"]
        self.intact={k:self.result[k] for k in ("elf","overall","first","panel")}
        self.weak=dict(self.intact,overall=self.result["weak_overall"],elf=self.result["weak_elf"])
        self.cards=Mock(side_effect=self.result["cards"].__getitem__)

    def run_checks(self,weak=None):
        self.evaluate=Mock(side_effect=[self.intact,weak or self.weak])
        return fast.confirm(self.history,"D",self.evaluate,lambda x:x,self.cards)

    def test_equivalence(self):
        self.assertEqual(self.run_checks(),self.result)
        self.assertEqual(self.cards.call_count,len(rules.requirements("D")))

    def test_failures(self):
        self.assertIsNone(self.run_checks(self.intact))
        self.cards.assert_not_called()
        self.intact["elf"]=[0]*1000
        self.assertIsNone(self.run_checks())
        self.assertEqual(self.evaluate.call_count,1)
        self.cards.assert_not_called()

    def test_first_bad_card_stops(self):
        self.result["cards"][rules.requirements("D")[0]]["used"]=0
        self.assertIsNone(self.run_checks())
        self.assertEqual(self.cards.call_count,1)

    def test_no_false_elimination(self):
        rng=random.Random(109)
        for _ in range(4000):
            n=rng.randrange(101)
            used=rng.randrange(n+1)
            gains=rng.randrange(min(n,10)+1)
            losses=rng.randrange(n-gains+1)
            m=100-n
            g=rng.randrange(m+1)
            x=dict(offers=100,changed=100,used=used+rng.randrange(m+1),alt_gains=gains+g,
                   alt_losses=losses+rng.randrange(m-g+1))
            if rules.card_pass(x):
                self.assertTrue(fast.possible(n,used,gains,losses,n))
        self.assertFalse(fast.possible(50,50,15,0,50))
        self.assertFalse(fast.possible(98,5,0,0,98))
        self.assertFalse(fast.possible(75,70,0,0,780))

    def test_backoff(self):
        self.assertEqual(fast.throttle(4,3,100,91,0),(2,0))
        self.assertEqual(fast.throttle(2,1,100,85,0),(1,0))
        self.assertEqual(fast.throttle(2,1,100,103,1),(2,0))
        self.assertEqual(fast.throttle(2,2,100,103,1),(2,0))

    def test_limit(self):
        data=dict(one_worker_gpu=100,tests=[
            dict(workers=i,updates=6,gpu=g,estimated_per_hour=i*100,weight="m",trace="a")
            for i,g in [(2,98),(3,92),(4,110)]])
        self.assertEqual(fast.worker_limit(data),2)
        data["tests"][0]["updates"]=3
        self.assertEqual(fast.worker_limit(data),1)


if __name__=="__main__":
    unittest.main()
