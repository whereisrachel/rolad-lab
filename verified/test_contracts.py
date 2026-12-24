"""Fast regression tests. No hub, GPU or live training required."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import arena as a
import numpy as np
from buffer import Ledger
from league import interval, schedule, validate
from paired import contrast
from playtest import variant
from pressure import Committee, rehearsal_world
from search import Budget, State, propose
from sequence import apprentice_first
from transfer import SIX, scenarios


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

    def test_sixth_and_hidden_facts(self):
        m = a.Match("o", 1)
        o = {k: np.zeros((1, 12, 16), np.uint8) for k in a.K}
        o["global_"] = np.zeros((1, 23), np.uint8)
        o["global_"][0, 4] = 2
        for i in range(6):
            o["cards_"][0, i, :3] = [0, i + 1, 2]
        o["cards_"][0, 6, :6] = [0, 7, 2, 0, 1, 7]
        o["cards_"][0, 7, :6] = [0, 8, 4, 1, 1, 6]
        o["cards_"][0, 8, :6] = [0, 9, 5, 1, 1, 1]
        with patch.object(a, "IDS", {i: i for i in range(1, 10)}, create=True):
            s = State.observe(m, 1, (1, 2, 3, 4, 5), [], o)
            self.assertEqual(s.draw, (6,))
            self.assertEqual(s.exposed, ((5, 1, 9),))
            for orders, _ in propose(s, Budget()):
                self.assertEqual(orders[1][:6], (1, 2, 3, 4, 5, 6))
                self.assertCountEqual(orders[0], self.deck["o"])
                self.assertCountEqual(orders[1], self.deck[a.FOCUS])
            o["global_"][0, 4] = 1
            self.assertFalse(State.observe(m, 1, (1, 2, 3, 4, 5), [], o).draw)

    def test_paired_wins(self):
        sample = [(1, 1), (0, 0)] + [(0, 1)] * 6
        result = contrast(sample)
        self.assertEqual(result["wins"], [1, 7])
        self.assertEqual(result["paired_two_sided"], 0.03125)
        self.assertEqual(contrast([(1, 1)])["paired_two_sided"], 1)
        with self.assertRaises(a.Invalid):
            contrast([])

    def test_rehearsal_does_not_receive_the_table(self):
        match = a.Match("o", 1)
        seen = (1, 2, 3, 4, 5)
        simulated = rehearsal_world(match, seen)
        self.assertEqual(simulated, rehearsal_world(match, seen))
        self.assertEqual(simulated[0][0][:5], seen)
        self.assertCountEqual(simulated[0][1], self.deck[a.FOCUS])
        with self.assertRaises(a.Invalid):
            rehearsal_world(match, self.deck["o"])

    def test_committee_uses_restricted_menu(self):
        class Expert:
            def __init__(self, i):
                self.id = str(i)
                self.vote = int(i == 0)

            def zero(self):
                return 0

            def predict(self, o, mem, restrict):
                opts = [0, 1]
                return (
                    mem + 1,
                    opts if self.vote == 0 else opts[::-1],
                    0.0,
                    np.array([1.0 - self.vote, float(self.vote), 1e6]),
                )

        c = Committee([Expert(i) for i in range(3)])
        mem = c.zero()
        next_mem, rank, _, scores = c.predict({"global_": np.array([[0, 0, 0, 0, 2]])}, mem)
        self.assertEqual(rank, [0, 1])
        self.assertEqual(next_mem, [1, 1, 1])
        self.assertEqual(c.stats["override"], 1)
        self.assertTrue(np.isneginf(scores[2]))
        with self.assertRaises(a.Invalid):
            Committee([Expert(1)] * 3)

    def test_apprentice_trigger(self):
        o = {k: np.zeros((1, 3, 12), np.uint8) for k in ("cards_", "actions_")}
        o["global_"] = np.zeros((1, 23), np.uint8)
        o["global_"][0, 4] = 2
        o["actions_"][0, :2, 0] = [1, 2]
        o["actions_"][0, :2, 3] = 1
        o["actions_"][0, :2, 4] = [8, 3]
        o["cards_"][0, :, 1] = [1, 2, 3]
        o["cards_"][0, :, 2] = 2
        with patch.object(a, "IDS", {1: 17473466, 2: 30603688, 3: 24088928}, create=True):
            self.assertEqual(apprentice_first(o, [0, 1]), 1)
            self.assertEqual(apprentice_first(o, [0]), 0)
            o["cards_"][0, 2, 4] = 1
            self.assertEqual(apprentice_first(o, [0, 1]), 0)

            o["cards_"][0, 2, 4] = 0
            o["global_"][0, 4] = 4
            self.assertEqual(apprentice_first(o, [0, 1]), 0)

    def test_partner_swaps(self):
        m = a.Match("o", 1)
        self.deck[a.FOCUS] = SIX + tuple(range(47))
        for i in range(24):
            samples = list(scenarios(m, i))
            self.assertEqual(samples, list(scenarios(m, i)))
            self.assertEqual(len(samples), 5)
            (foe, base), seed = samples[0][1]
            self.assertEqual(base[:6], SIX)
            for j, (_, ((other, own), rng)) in enumerate(samples):
                self.assertEqual((other, rng), (foe, seed))
                self.assertCountEqual(own, base)
                self.assertEqual(own[3:6], SIX[3:])
                self.assertEqual(
                    [k for k in range(3) if own[k] != base[k]], [[], [0], [1], [2], [0, 1, 2]][j]
                )

    def test_duplicate_opponent_hands_do_not_count(self):
        from search import evaluate

        s = State(self.m, 0, (1, 2, 3, 4, 5), (), "root")
        w = a.deal(self.m, "duplicate", 0)
        with (
            patch("search.propose", return_value=[w, w]),
            patch("search.replay", return_value=(None, None, [0, 1], 1)),
        ):
            result = evaluate(s, [], Budget(2, 2, 2))
            self.assertIsNone(result["choice"])
            self.assertEqual(result["accepted"], 1)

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
