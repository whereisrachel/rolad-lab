import unittest
from paired_timing import preferences,paired,vote,verify


def pair(a,b):
    return dict(base=dict(deal="A",actions="0102",win=a),
                other=dict(deal="A",actions="0103",win=b),
                point=dict(step=1,old=2,new=3,used=True,card=1,student=False),state=[1])


class TimingTest(unittest.TestCase):
    def test_low_support(self):
        self.assertFalse(vote([(1,True)]*4,False))
        self.assertTrue(vote([(1,False)]*3+[(.5,True)]*2,True))
        self.assertFalse(vote([(.3,True)]*10+[(.8,False)]*4,True))

    def test_labels(self):
        rows=[pair(1,0),pair(0,1),pair(0,0),pair(1,1)]
        self.assertEqual(list(preferences(dict(split="practice",rows=rows))),
                         [[1,[1],True],[1,[1],False]])
        with self.assertRaises(ValueError):
            list(preferences(dict(split="holdout",rows=rows)))

    def test_net(self):
        rows=[pair(0,1)]*4+[pair(1,0)]*2+[dict(base=dict(win=1),point=None)]
        s=paired(rows,"student",True)
        self.assertEqual((s["before"],s["after"],s["changes"],s["p_two_sided"]),(3,5,6,.6875))
        self.assertNotIn("p_two_sided",paired(rows,"student"))
        self.assertEqual(paired([],"student",True)["p_two_sided"],1)

    def test_drift(self):
        for change in [dict(deal="B"),dict(actions="0203"),dict(actions="01"),dict(actions="0102")]:
            row=pair(0,1)
            row["other"].update(change)
            with self.assertRaises(ValueError):
                paired([row],"student")


if __name__=="__main__":
    unittest.main()
