"""Baselines and scores used by the rolling ETAS test."""

import unittest

import numpy as np

from elfquake.models import etas_rolling as rolling


class RollingTests(unittest.TestCase):
    def test_recent_blend_uses_only_the_week_before_each_anchor(self):
        times = np.array([2.0, 9.0, 10.0, 10.5])
        cells = np.array([0, 0, 1, -1])
        out = rolling.recent_blend(np.array([1.0, 2.0]), times, cells, np.array([10.0, 11.0]), 1)
        np.testing.assert_allclose(out[0], [(1 + 1 / 7) / 2, 1.0])
        np.testing.assert_allclose(out[1], [(1 + 1 / 7) / 2, (2 + 1 / 7) / 2])

    def test_caught_counts_events_in_top_ranked_windows(self):
        observed = np.array([[3, 0], [0, 1]])
        expected = np.array([[0.9, 0.1], [0.2, 0.3]])
        self.assertEqual(rolling.caught(observed, expected, 0.25), 0.75)
        self.assertEqual(rolling.caught(observed, expected, 0.5), 1.0)

    def test_true_rate_scores_best(self):
        rng = np.random.default_rng(4)
        rate = rng.gamma(1, 1, (400, 5))
        observed = rng.poisson(rate)
        self.assertGreater(rolling.log_likelihood(observed, rate).sum(),
                           rolling.log_likelihood(observed, rate * 1.5).sum())

    def test_isolated_ignores_later_smaller_and_distant_events(self):
        t = np.array([0.0, 1.0, 2.0, 3.0, 200.0])
        x = np.array([0.0, 10.0, 300.0, 10.0, 0.0])
        magnitudes = np.array([4.5, 4.0, 4.0, 5.0, 4.0])
        out = rolling.isolated(t, x, np.zeros(5), magnitudes)
        np.testing.assert_array_equal(out, [True, False, True, True, True])

    def test_large_fraction_recovers_a_known_b_value(self):
        magnitudes = np.round(2.45 + np.random.default_rng(2).exponential(1 / np.log(10), 200000), 1)
        fraction, b = rolling.large_fraction(magnitudes)
        self.assertAlmostEqual(b, 1.0, delta=0.02)
        self.assertAlmostEqual(fraction, 10 ** -1.5, delta=0.003)

    def test_interval_resamples_years(self):
        years = np.repeat([1, 2, 3], 4)
        low, high = rolling.interval(np.full(12, 0.5), np.ones(12), years)
        self.assertEqual((low, high), (0.5, 0.5))


if __name__ == "__main__":
    unittest.main()
