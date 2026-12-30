"""Averaged ranges cover simulated sequences, use only closed windows, and count a sequence once."""

import unittest

import numpy as np

from elfquake.models import etas_shock_range as shock


class ShockRangeTests(unittest.TestCase):
    def test_overlapping_windows_share_one_vote(self):
        weights = shock.sequence_weights(np.array([0.0, 1.0, 2.0, 100.0]))
        np.testing.assert_allclose(weights, [1 / 3, 1 / 3, 1 / 3, 1])

    def test_covers_sequences_that_differ_from_each_other(self):
        rng = np.random.default_rng(3)
        inside = {m: [] for m in shock.METHODS}
        for _ in range(12):
            anchors = 100.0 * np.arange(20)
            mean = np.exp(rng.uniform(-1, 2.5, 20))
            observed = rng.poisson(mean * 1.3 * rng.gamma(2.0, 0.5, 20))
            result = shock.ranges(anchors, 7, observed, mean, observed, mean)
            for m, rows in result.items():
                ok = np.isfinite(rows[:, 0])
                inside[m].extend((observed[ok] >= rows[ok, 0]) & (observed[ok] <= rows[ok, 1]))
        self.assertEqual(len(inside["averaged"]), 12 * 17)
        self.assertGreater(np.mean(inside["averaged"]), 0.93)

    def test_only_closed_windows_are_used(self):
        anchors, mean = np.array([0.0, 50.0, 100.0, 150.0, 153.0]), np.full(5, 3.0)
        a = shock.ranges(anchors, 7, np.array([3, 4, 2, 3, 3]), mean, np.array([3, 4, 2, 3, 3]), mean)
        b = shock.ranges(anchors, 7, np.array([3, 4, 2, 40, 3]), mean, np.array([3, 4, 2, 40, 3]), mean)
        self.assertTrue(np.isnan(a["averaged"][:3]).all())
        np.testing.assert_allclose(a["averaged"][4], b["averaged"][4])

    def test_smaller_shocks_skip_those_soon_after_a_large_one(self):
        t = np.array([0.0, 10.0, 20.0, 60.0, 70.0])
        magnitudes = np.array([4.6, 5.2, 4.7, 4.5, 4.9])
        cells = np.array([1, 1, 1, 1, -1])
        self.assertEqual(shock.smaller_shocks(t, magnitudes, cells).tolist(), [0, 3])


if __name__ == "__main__":
    unittest.main()
