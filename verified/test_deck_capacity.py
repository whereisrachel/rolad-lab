import unittest
from deck_capacity import adjust, choose_limit


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.report = dict(one_worker_gpu=1000, tests=[
            dict(workers=w, gpu=g, estimated_per_hour=r, updates=7,
                 trace=["fixture"], weight="model")
            for w,g,r in [(2,980,4200),(3,910,5400)]])

    def test_limit(self):
        self.assertEqual(choose_limit(self.report), 3)
        third = self.report["tests"][1]
        for k, value in [("gpu",899), ("estimated_per_hour",4199), ("updates",3)]:
            old = third[k]
            third[k] = value
            self.assertEqual(choose_limit(self.report), 2)
            third[k] = old
        third["trace"] = ["different"]
        with self.assertRaises(ValueError):
            choose_limit(self.report)

    def test_hysteresis(self):
        state = 2, 0
        for rate, target in [(940,2),(950,3),(920,3),(880,3),(895,2),
                             (905,2),(795,1),(940,1),(939,2)]:
            state = adjust(3,state[0],1000,rate,state[1])
            self.assertEqual(state[0], target)

    def test_boundaries(self):
        for cap in [1,2,3]:
            for rate in [700,895,900,925,980,1100]:
                for width in range(1,cap+1):
                    for streak in (-1,0,1):
                        result, _ = adjust(cap,width,1000,rate,streak)
                        self.assertTrue(1 <= result <= cap)


if __name__ == "__main__":
    unittest.main()
