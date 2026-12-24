"""Fast regression tests. No hub, GPU or live training required."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import arena as a
import numpy as np
from buffer import Ledger
from league import interval, schedule, validate
from playtest import variant
from search import Budget, State, propose


class Retention(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "pool.db"
        self.v = dict(list="53", engine="e1", model="m1", rules="r1")

    def rows(self, start, end):
        return [dict(origin=i, created=i, data=i) for i in range(start, end)]

    def test_restart_and_reverse_order(self):
        db = Ledger(self.path, self.v, capacity=50)
        for j in reversed(range(8)):
            db.ingest(self.v, self.rows(50 * j, 50 * j + 50), 400)
        self.assertEqual([r for _, r in db.take(27, 400)], list(range(350, 377)))
        db.close()
        db = Ledger(self.path, self.v, capacity=50)
        db.ingest(self.v, self.rows(0, 400), 400)
        self.assertEqual([r for _, r in db.take(50, 400)], list(range(377, 400)))
        db.ingest(self.v, [dict(origin="late", created=320, data="old")], 400)
        self.assertFalse(db.take(50, 400))
        self.assertEqual(db.counts(), dict(expired=350, reserved=50))
        db.close()

    def test_invalid(self):
        db = Ledger(self.path, self.v, ttl=5)
        for name in self.v:
            with self.assertRaises(ValueError):
                db.ingest({**self.v, name: "different"}, self.rows(99, 100), 100)
        for r in [self.rows(101, 102), self.rows(90, 92), [{}], self.rows(99, 100) + [{}]]:
            with self.assertRaises(ValueError):
                db.ingest(self.v, r, 100)
        self.assertFalse(db.take(20, 100))
        db.ingest(self.v, self.rows(99, 100) * 2, 100)
        self.assertEqual(db.counts(), {"ready": 1})
        self.assertFalse(db.take(20, 105))
        db.close()


class Games(unittest.TestCase):
    def setUp(self):
        self.m = a.Match("o", 0)
        self.deck = {
            a.FOCUS: tuple(range(53)),
            "o": (14558127,) + tuple(range(40)),
            "swap": tuple(range(1, 54)),
        }
        patcher = patch.object(a, "DECK", self.deck, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_natural_and_stress(self):
        for i in range(30):
            w = a.deal(self.m, "screen", i, True)
            self.assertIn(14558127, w[0][1][:5])
            self.assertNotEqual(w, a.deal(self.m, "confirmation", i, True))
            for mode in ["identity", "reshuffle", "swap"]:
                v = variant(self.m, w, "swap" if mode == "swap" else a.FOCUS, mode, i)
                self.assertEqual(w[0][1], v[0][1])
                self.assertEqual(w[1], v[1])
                if mode == "identity":
                    self.assertEqual(v, w)
                if mode == "reshuffle":
                    self.assertEqual(v[0][0][:5], w[0][0][:5])
                if mode == "swap":
                    self.assertEqual(sum(x != y for x, y in zip(w[0][0], v[0][0], strict=True)), 1)
        with self.assertRaises(a.Invalid):
            variant(self.m, w, a.FOCUS, "swap", 29)

    def test_belief(self):
        for seat in (0, 1):
            m = a.Match("o", seat)
            for turn in (1, 2, 5, 9):
                s = State(m, seat, (0, 1, 2, 3, 4), ((str(turn), 4),), "visible")
                proposals = list(propose(s, Budget()))
                self.assertEqual(proposals, list(propose(s, Budget())))
                self.assertEqual(len({w[0][1 - seat] for w in proposals}), len(proposals))
                for w in proposals:
                    self.assertEqual(w[0][seat][:5], s.opening)

    def test_no_pendulum_summon(self):
        o = {"actions_": np.zeros((1, 128, 12), np.uint8), "cards_": np.zeros((1, 1, 10), np.uint8)}
        with patch.object(a, "IDS", {1: 42}, create=True), patch.object(a, "PEND", {42}, create=True):
            o["actions_"][0, :2, 0] = 1
            o["actions_"][0, :2, 3] = 1
            o["actions_"][0, :2, 4] = [3, 8]
            o["cards_"][0, 0, 1:3] = [1, 4]
            self.assertEqual(a.legal(o), [1])
            self.assertEqual(a.legal(o, False), [0, 1])
            o["actions_"][0, :, 3] = 1
            with self.assertRaises(a.Invalid):
                a.legal(o)

    def test_errors_quarantined(self):
        class Fake:
            def step(self, action):
                return {}, [1], [True], [False], dict(to_play=[1], win_reason=[1])

        with patch.object(a.core, "engine_errors", return_value=0):
            self.assertEqual(a.step(Fake(), 0, 0, 999)[2], (0, 1))
            with self.assertRaises(a.Invalid):
                a.step(Fake(), 0, 0, 1000)
        with patch.object(a.core, "engine_errors", return_value=1):
            with self.assertRaises(a.Invalid):
                a.step(Fake(), 0, 0, 1)

    def test_statistics(self):
        self.assertEqual(len(set(schedule(2, False))), 20)
        self.assertLessEqual(interval([1])["lower"], 0)
        with self.assertRaises(a.Invalid):
            interval([])
        with self.assertRaises(a.Invalid):
            validate(dict(key=["o", 0, 0, False], arms=[]), {})


if __name__ == "__main__":
    unittest.main()
