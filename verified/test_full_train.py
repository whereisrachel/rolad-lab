"""CPU checks for full-network continuation. No live state is modified."""
import unittest
from unittest.mock import Mock, patch

import numpy as np
import torch

from full_train import a, log_policy, own_returns, rollout_masks, validate, Trainer
from league_fast import ParallelGames, d
from rollout_graph import bucket


class FullNetworkTests(unittest.TestCase):
    def test_cohorts_preserve_opponents_seats_and_frozen_roles(self):
        def fake(seed, width):
            return Mock(seats=np.repeat([0,1]*5,width))
        net = a.RNNAgent()
        with patch.object(d, "DEVICE", "cpu"), patch("full_train.ParallelGames", side_effect=fake):
            old, left, right = [Trainer(net, None, net, 7, i) for i in (None,0,1)]
        for t in (old,left,right):
            self.assertEqual(t.size, 320 if t is old else 160)
        def roles(t):
            code = t.learner.astype(int) + 2*t.frozen.numpy()
            return np.stack([np.bincount(row,minlength=4) for row in code.reshape(10,-1)])
        np.testing.assert_array_equal(roles(old),roles(left)+roles(right))

    def test_menu_widths_and_cap(self):
        self.assertEqual([bucket(i) for i in (0,16,17,25,33,49,65,97,127)],
                         [16,16,24,32,48,64,96,128,128])
        with self.assertRaises(a.Invalid):
            bucket(128)

    def test_packed_masks_keep_all_lane_and_action_bits(self):
        rng = np.random.default_rng(12)
        masks = [rng.random(shape) < .5 for shape in [320]*4 + [(320, 128)]]
        with patch.object(d, "DEVICE", "cpu"):
            packed = rollout_masks(*masks)
        for actual, expected in zip(packed, masks, strict=True):
            torch.testing.assert_close(actual, torch.from_numpy(expected))

    def test_overlap_rejects_bad_terminals_before_counting_games(self):
        for cause in ("truncated", "reward", "length", "reset"):
            with self.subTest(cause=cause):
                pool = object.__new__(ParallelGames)
                env = Mock()
                pool.envs = [env]
                pool.count = np.zeros((1, 2), int)
                pool.length = np.zeros(d.BATCH, int)
                pool.reset = np.zeros(d.BATCH, bool)
                end = np.zeros(d.BATCH, bool)
                reward = np.zeros(d.BATCH)
                tr = np.zeros(d.BATCH, bool)
                if cause == "length":
                    pool.length[2] = 999
                elif cause == "reset":
                    pool.reset[2] = end[2] = True
                    reward[2] = 1
                elif cause == "truncated":
                    tr[2] = True
                else:
                    end[2] = True
                env.recv.return_value = ({}, reward, end, tr, dict(env_id=np.arange(d.BATCH)))
                pool.send_moves(np.zeros(d.BATCH, np.int32))
                env.recv.assert_not_called()
                with self.assertRaisesRegex(a.Invalid, "invalid training terminal lane=2"):
                    pool.receive_moves()
                self.assertFalse(pool.count.any())

    def test_resume_requires_finite_matching_moments(self):
        net = torch.nn.Linear(3, 1)
        opt = torch.optim.Adam(net.parameters(), lr=.00003)
        net(torch.ones(2, 3)).sum().backward()
        opt.step()
        state = dict(model=net.state_dict(), optim=opt.state_dict(), lr=.00003)
        validate(state)
        moment = state["optim"]["state"][0]["exp_avg_sq"]
        for bad in (-.1, float("inf"), float("nan")):
            moment.fill_(bad)
            with self.assertRaises(a.Invalid):
                validate(state)
        moment.zero_()
        state["optim"]["state"].pop(0)
        with self.assertRaises(a.Invalid):
            validate(state)

    def test_masked_actions_have_zero_probability_and_gradient(self):
        logits = torch.tensor([[0., 100., 1.]], requires_grad=True)
        logp = log_policy(logits, torch.tensor([[False, True, False, True]]))
        self.assertEqual(logp.exp()[0, 1].item(), 0)
        logp[0, 2].backward()
        self.assertEqual(logits.grad[0, 1].item(), 0)

    def test_opponent_terminal_and_reset(self):
        sides = np.array([True, False, False, True, True])[:, None]
        rewards = np.array([0., 0., -1., 0., -1.])[:, None]
        reset = np.array([False, False, False, True, False])[:, None]
        adv = own_returns(np.zeros_like(rewards), sides, rewards, rewards != 0, reset,
                          np.array([.9]), lam=1.)
        np.testing.assert_array_equal(adv.flatten(), [1., -1., -1., 0., -1.])

    def test_training_unroll_matches_separate_player_inference(self):
        torch.set_num_threads(1)
        torch.manual_seed(9)
        net = a.RNNAgent()
        n, t = 2, 4
        obs = {k:torch.zeros(t, n, *dims, dtype=torch.uint8) for k,dims in
               zip(a.K, [(160,41), (23,), (128,12), (32,14)])}
        obs["actions_"][:, :, :2, 3] = 1
        obs["global_"][2, 0, -1] = 1
        first = torch.tensor([[1,0],[0,0],[0,1],[1,1]], dtype=torch.bool)
        done = obs["global_"][:, :, -1] != 0
        start = [net.init_rnn_state(n) for _ in range(2)]
        memory, values = start, []
        with torch.no_grad():
            for i in range(t):
                memory, _, v, _ = net.step({k:x[i] for k,x in obs.items()}, *memory, first[i], done[i])
                values.append(v)
        final, logits, v, valid = net.unroll({k:x.flatten(0,1) for k,x in obs.items()},
                                            *start, done.flatten(), first.flatten())
        torch.testing.assert_close(v, torch.cat(values))
        torch.testing.assert_close(valid, ~done.flatten())
        for pair, expected in zip(final, memory):
            for x,y in zip(pair, expected):
                torch.testing.assert_close(x, y)
        (logits[:, 0].sum()+v.sum()).backward()
        self.assertTrue(all(p.grad is not None and torch.isfinite(p.grad).all() for p in net.parameters()))


if __name__ == "__main__":
    unittest.main()
