"""Simulated cascades against exact expectations, and scores against known answers."""

import unittest

import numpy as np

from elfquake.models import etas_simulation as sim
from elfquake.models.etas import Projection, _omori_cdf
from elfquake.models.etas_long import Grid

P = {"mu": 1.0, "K": 0.4, "alpha": 0.9, "c": 0.01, "p": 1.1, "D": 1.0, "q": 1.9, "gamma": 0.7}


class SimulationTests(unittest.TestCase):
    def setUp(self):
        projection = Projection(42.0, 13.0)
        self.grid = Grid(40, 11, 4, 4, 1.0, np.ones(16, dtype=bool), projection)
        x, y = projection.xy(np.array([42.5]), np.array([13.5]))
        self.history = (np.array([0.2]), x, y, np.array([6.0]), np.array([60.0]))
        self.mass = self.grid.trigger_mass(P, sim.M0, x, y, np.array([6.0]))[0]

    def draw(self, variant, shape=5.0, rate=2.0, draws=3000, horizon=1.0):
        return sim.simulate(P, 1.0, self.grid, self.history, np.full(16, 0.2), np.full(16, shape),
                            np.full(16, rate), horizon, draws, np.random.default_rng(3), variant)

    def test_first_generation_matches_the_exact_mean(self):
        share = float(_omori_cdf(1.2, P) - _omori_cdf(0.2, P))
        exact = 0.2 + 2.5 * 60 * share * self.mass
        for variant in sim.VARIANTS:
            first = self.draw(variant)[0].mean(axis=0)
            np.testing.assert_allclose(first.sum(), exact.sum(), rtol=0.03)
            np.testing.assert_allclose(first[10], exact[10], rtol=0.04)

    def test_spread_keeps_the_mean_and_widens_the_range(self):
        plain, wide = (np.add(*self.draw(v)[:2]).sum(axis=1) for v in ("sim", "sim_spread"))
        self.assertAlmostEqual(wide.mean() / plain.mean(), 1, delta=0.05)
        self.assertGreater(wide.var(), 2 * plain.var())

    def test_delays_follow_the_conditional_omori_law(self):
        u = np.linspace(0.0005, 0.9995, 1000)
        delay = sim.omori_delay(u, np.full(1000, 0.5), np.full(1000, 3.0), P)
        low, high = _omori_cdf(0.5, P), _omori_cdf(3.0, P)
        np.testing.assert_allclose((_omori_cdf(delay, P) - low) / (high - low), u, atol=1e-9)

    def test_no_history_gives_background_only(self):
        self.history = tuple(np.zeros(0) for _ in range(5))
        first, _, _, capped = self.draw("sim_spread")
        self.assertAlmostEqual(first.sum(axis=1).mean(), 3.2, delta=0.15)
        self.assertEqual(capped, 0)


class ScoreTests(unittest.TestCase):
    def test_scores_match_scipy(self):
        from scipy.stats import nbinom, poisson
        y, mean, d = np.array([[0, 3]]), np.array([[0.5, 2.0]]), np.array([[1.5, 4.0]])
        self.assertAlmostEqual(sim.log_score(y, mean)[0], poisson.logpmf(y, mean).sum())
        self.assertAlmostEqual(sim.log_score(y, mean, d)[0], nbinom.logpmf(y, mean / d, 1 / (1 + d)).sum())

    def test_crps_matches_its_definition(self):
        x = np.array([[1, 4, 4, 9]])
        direct = np.abs(x - 3).mean() - np.abs(x[0][:, None] - x[0]).mean() / 2
        self.assertAlmostEqual(sim.crps(x, np.array([3]))[0], direct)

    def test_shape_ignores_its_own_and_later_years(self):
        years = np.repeat([2009, 2010, 2011], 50)
        mean = np.ones((150, 2))
        observed = np.ones((150, 2), dtype=int)
        chosen = sim.choose_shape(observed, mean, years)
        self.assertEqual(chosen[2009], sim.FIRST_SHAPE)
        observed[100:] = [0, 40]
        self.assertEqual(sim.choose_shape(observed, mean, years), chosen)

    def test_learned_range_uses_only_closed_windows(self):
        anchors = np.array([0.0, 10.0, 20.0, 30.0, 30.5])
        observed = np.array([14, 15, 13, 14, 14])
        mean, ones = np.full(5, 10.0), np.full(5, 0.1)
        rows = sim.learned_range(anchors, 1.0, observed, mean, ones, observed // 10)
        self.assertEqual([row["anchor_days"] for row in rows], [30.0, 30.5])
        self.assertEqual(rows[0]["multiplier"], 1.4)
        observed[3] = 5000                      # still open when the last range is issued
        again = sim.learned_range(anchors, 1.0, observed, mean, ones, observed // 10)
        self.assertEqual(again[1]["M2.5+"]["range"], rows[1]["M2.5+"]["range"])


if __name__ == "__main__":
    unittest.main()
