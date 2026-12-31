"""Shaking chances fall with distance, use only the past, count windows once and leave doubtful sites out."""

import unittest

import numpy as np

from elfquake.models import shaking_chance as shaking
from elfquake.models.etas_shock_chance import fit_logistic, log_score


def stations(x, pga=None, start=-100.0, end=1000.0):
    n = len(x)
    out = shaking.Stations.__new__(shaking.Stations)
    out.names, out.x, out.y, out.vs30 = np.arange(n).astype(str), np.array(x, float), np.zeros(n), np.full(n, 600.0)
    out.start, out.end, out.pga = np.full(n, start), np.full(n, end), pga or {}
    return out


class ShakingChanceTests(unittest.TestCase):
    def test_reach_falls_with_distance_and_level(self):
        distance, low = shaking.reach_table(10.0, 600.0, 0.03)
        _, high = shaking.reach_table(50.0, 600.0, 0.03)
        self.assertTrue((np.diff(low) <= 0).all() and (high <= low).all())
        self.assertTrue(0 < low[0] <= 0.03)
        self.assertLess(low[distance == 50][0], low[0] / 5)

    def test_outcomes_yes_no_and_unknown(self):
        # An M4.5 at x = 0: site 0 reached the level, 1 did not, 2 is close without a record, 3 is far without one.
        sites = stations([0, 5, 5, 200], {("a", 0): 30.0, ("a", 1): 3.0})
        large = np.array(["a", "b"]), np.array([5.0, 50.0]), np.zeros(2), np.zeros(2), np.array([4.5, 6.0])
        self.assertEqual(shaking.outcomes(np.arange(4), sites, large, 0, 7, 10.0).tolist(), [1, 0, -1, 0])
        self.assertEqual(shaking.outcomes(np.arange(4), sites, large, 6, 13, 10.0).tolist(), [0, 0, 0, 0])

    def test_an_opening_earthquake_missing_from_the_catalog_still_counts(self):
        square = np.zeros((1, 1)), np.zeros((1, 1)), np.array([[0.5]])
        site, opener = (np.array([5.0]), np.array([0.0]), np.array([600.0])), (0.0, 0.0, 4.4)
        with_it = tuple(np.array([v]) for v in (9.0, 0.0, 0.0, 4.4))
        a, b = (shaking.site_inputs(*site, opener, c, 9.1, square, 0.03, (10.0,)) for c in (with_it, tuple(np.array([]) for _ in range(4))))
        np.testing.assert_allclose(a[0], b[0])
        self.assertEqual(a[1][10.0], b[1][10.0])

    def test_sites_need_records_on_both_sides_of_the_window(self):
        sites = stations([0, 0, 0, 80])
        sites.start[1], sites.end[2] = 5.0, 12.0
        self.assertEqual(sites.near(0, 0, 5.0, 12.5).tolist(), [0])

    def sample(self, windows=140, sites=6, seed=3):
        rng = np.random.default_rng(seed)
        window = np.repeat(np.arange(windows), sites)
        mean = np.repeat(np.exp(rng.uniform(-4, 1, windows)), sites) * np.tile(np.geomspace(1, 0.05, sites), windows)
        outcome = rng.random(len(mean)) < -np.expm1(-mean)
        return window, 10.0 * window, outcome, rng.normal(size=(len(mean), 6)), {"zone": mean.reshape(-1, sites).mean(1).repeat(sites), "shaking": mean}

    def test_true_rates_win_and_are_calibrated(self):
        window, anchor, outcome, features, means = self.sample()
        got = shaking.rolling(7, window, anchor, outcome, features, means)
        ok = np.isfinite(got["shaking"])
        self.assertEqual(ok.sum(), 100 * 6)
        self.assertAlmostEqual(got["shaking"][ok].mean() / outcome[ok].mean(), 1, delta=0.2)
        for m in ("rate", "activity", "zone"):
            self.assertGreater(log_score(got["shaking"][ok], outcome[ok]).mean(), log_score(got[m][ok], outcome[ok]).mean())

    def test_open_windows_are_not_used(self):
        window, anchor, outcome, features, means = self.sample(windows=60)
        anchor = np.where(window == 59, anchor[window == 58][0] + 3, anchor)
        changed = np.where(window == 58, ~outcome, outcome)
        a, b = (shaking.rolling(7, window, anchor, o, features, means) for o in (outcome, changed))
        for m in shaking.MODELS:
            np.testing.assert_allclose(a[m][window == 59], b[m][window == 59], rtol=1e-12)

    def test_weights_match_repeated_rows(self):
        rng = np.random.default_rng(1)
        x, y = rng.normal(size=(60, 2)), (rng.random(60) < 0.4).astype(float)
        weight = np.ones(60)
        weight[:20] = 2
        # Compare slopes on a fixed scale: the centre and spread ignore the weights.
        centre, spread, beta = fit_logistic(x, y, weight)
        p = 1 / (1 + np.exp(-(np.c_[np.ones(60), (x - centre) / spread] @ beta)))
        gradient = np.c_[np.ones(60), (x - centre) / spread].T @ (weight * (y - p)) - np.array([1e-3, 1, 1]) * beta
        np.testing.assert_allclose(gradient, 0, atol=1e-6)


if __name__ == "__main__":
    unittest.main()
