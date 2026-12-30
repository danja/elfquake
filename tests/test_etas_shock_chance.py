"""Chances after a shock recover a known truth, use only the past, and group sequences."""

import unittest

import numpy as np

from elfquake.models import etas_shock_chance as chance


class ShockChanceTests(unittest.TestCase):
    def test_grid_chance_matches_the_negative_binomial(self):
        from scipy.stats import nbinom

        r, centre = chance.SHAPES[4], chance.MULTIPLIERS[7] * 0.8
        self.assertAlmostEqual(chance.grid_chance([0.8])[7, 4, 0], 1 - nbinom.pmf(0, r, r / (r + centre)), places=10)

    def test_etas_is_calibrated_and_beats_the_rate_when_its_mean_is_informative(self):
        rng = np.random.default_rng(5)
        mean = np.exp(rng.uniform(-4, 1.5, 500))
        outcome = rng.poisson(1.5 * mean * rng.gamma(2, 0.5, 500)) > 0
        features = np.c_[rng.normal(4.3, 0.3, 500), rng.normal(4.4, 0.3, 500), rng.normal(1, 1, 500)]
        out = chance.rolling(10.0 * np.arange(500), 7, outcome, features, mean)
        ok = np.isfinite(out["etas"])
        self.assertEqual(ok.sum(), 460)
        self.assertAlmostEqual(out["etas"][ok].sum() / outcome[ok].sum(), 1, delta=0.15)
        gain = chance.log_score(out["etas"], outcome) - chance.log_score(out["rate"], outcome)
        self.assertGreater(gain[ok].mean(), 0.1)

    def test_only_closed_windows_are_used(self):
        anchors = np.r_[10.0 * np.arange(60), 593.0]
        rng = np.random.default_rng(1)
        outcome, features, mean = rng.random(61) < 0.3, rng.normal(size=(61, 3)), rng.random(61)
        changed = outcome.copy()
        changed[59] = not changed[59]
        a, b = (chance.rolling(anchors, 7, o, features, mean) for o in (outcome, changed))
        for m in chance.MODELS:
            self.assertEqual(a[m][60], b[m][60])

    def test_logistic_finds_the_direction(self):
        rng = np.random.default_rng(2)
        x = rng.normal(size=(400, 1))
        y = (rng.random(400) < 1 / (1 + np.exp(-(1.5 * x[:, 0] - 1)))).astype(float)
        self.assertAlmostEqual(chance.logistic(x, y, np.array([1.0])), 0.62, delta=0.1)
        self.assertLess(chance.logistic(x, np.zeros(400), np.array([1.0])), 0.02)

    def test_windows_use_the_past_for_features_and_near_cells_for_outcomes(self):
        t = np.array([0.0, 1.0, 1.05, 3.0, 4.0])
        cells = np.array([0, 0, 0, 1, 2])
        magnitudes = np.array([3.0, 4.2, 2.6, 4.1, 5.5])
        touching = np.array([[1, 1, 0], [1, 1, 1], [0, 1, 1]], bool)
        got = chance.windows(np.array([1.125, 3.125]), 7, (t, t, t, cells, magnitudes), touching)
        self.assertEqual(got["M4+"].tolist(), [True, True])
        self.assertEqual(got["M5+"].tolist(), [False, True])
        np.testing.assert_allclose(got["features"][0], [4.2, 4.2, np.log(3)])

    def test_sequences_link_through_shared_neighbours(self):
        times, x = np.array([0.0, 10.0, 80.0, 90.0, 400.0]), np.array([0.0, 500.0, 60.0, 440.0, 0.0])
        label = chance.sequences(times, x, np.zeros(5))
        self.assertEqual(label[0], label[2])
        self.assertEqual(label[1], label[3])
        self.assertEqual(len(set(label)), 3)

    def test_follow_up_counts_a_long_sequence_once(self):
        label = np.array([0, 0, 0, 1, 2, 3])
        outcome = np.array([True, True, True, False, False, False])
        flat = np.full(6, 0.5)
        etas = np.array([0.9, 0.9, 0.9, 0.5, 0.5, 0.5])
        got = chance.follow_up({"rate": flat, "size": flat, "activity": flat, "etas": etas}, outcome, label)
        self.assertAlmostEqual(got["each_sequence_counts_once"]["gain_over_rate"][0], np.log(1.8) / 4, places=3)
        self.assertEqual(got["first_window"]["windows"], 4)
        self.assertEqual(got["later_windows"]["yes"], 2)


if __name__ == "__main__":
    unittest.main()
