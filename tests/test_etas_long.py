"""The sparse ETAS fit must reproduce the dense one."""

import importlib.util
import unittest

import numpy as np

from elfquake.models import etas
from elfquake.models.etas import Projection
from test_etas import _synthetic_catalog

HAS_TORCH = importlib.util.find_spec("torch") is not None


def grid_around(projection, active=None):
    from elfquake.models.etas_long import Grid
    return Grid(40.0, 10.0, 8, 8, 0.5, np.ones(64, bool) if active is None else active, projection)


@unittest.skipUnless(HAS_TORCH, "torch not installed")
class SparseFitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from elfquake.models.etas_long import fit_etas_sparse
        cls.projection = Projection(42.0, 12.0)
        t, lat, lon, mag = cls.catalog = _synthetic_catalog(True)
        args = dict(times=t, latitudes=lat, longitudes=lon, magnitudes=mag, m0=1.5, fit_start=10.0,
                    fit_end=100.0, projection=cls.projection, device="cpu")
        cls.dense = etas.fit_etas(**args, steps=200)
        cls.sparse = fit_etas_sparse(**args, adam_steps=200, max_pairs=5000)

    def test_same_likelihood_and_parameters(self):
        self.assertAlmostEqual(self.sparse.log_likelihood, self.dense.log_likelihood, delta=0.05)
        for name in ("mu", "K", "alpha", "p"):
            self.assertAlmostEqual(self.sparse.params[name] / self.dense.params[name], 1, delta=0.05)

    def test_same_forecast_as_rectangles(self):
        from elfquake.models.etas_long import forecast
        grid = grid_around(self.projection)
        rectangles = [(grid.x_edges[c], grid.x_edges[c + 1], grid.y_edges[r], grid.y_edges[r + 1])
                      for r in range(8) for c in range(8)]
        anchors = np.array([100.0, 105.0])
        old = self.sparse.expected_counts(anchor_days=anchors, horizon_days=1.0, rectangles=rectangles,
                                          trigger_catalog=self.catalog, samples=20000)
        new = forecast(self.sparse, grid, self.catalog, anchors, 1.0)
        np.testing.assert_allclose(new.sum(), old.sum(), rtol=0.01)
        self.assertLess(np.abs(new - old).max(), 0.05 * old.max())

    def test_future_events_do_not_change_a_forecast(self):
        from elfquake.models.etas_long import forecast
        grid, (t, lat, lon, mag) = grid_around(self.projection), self.catalog
        added = tuple(np.append(v, value) for v, value in zip((t, lat, lon, mag), (100.5, 42.0, 12.0, 6.0)))
        order = np.argsort(added[0])
        base = forecast(self.sparse, grid, self.catalog, np.array([100.0, 101.0]), 1.0)
        more = forecast(self.sparse, grid, tuple(v[order] for v in added), np.array([100.0, 101.0]), 1.0)
        np.testing.assert_allclose(more[0], base[0])
        self.assertGreater(more[1].sum(), base[1].sum() + 0.1)


class GridTests(unittest.TestCase):
    def test_blocks_cover_targets_once_and_respect_the_lag(self):
        from elfquake.models.etas_long import target_blocks
        times = np.sort(np.random.default_rng(1).uniform(0, 900, 400))
        blocks, first, last = target_blocks(times, 365, 900, 2000)
        covered = np.concatenate([np.arange(a, b) for a, b in blocks])
        np.testing.assert_array_equal(covered, np.flatnonzero((times >= 365) & (times < 900)))
        lag = times[399] - times[first[399]:last[399]]
        self.assertTrue((lag > 0).all() and (lag < 365).all())
        self.assertGreaterEqual(times[399] - times[first[399] - 1], 365)

    def test_inactive_and_outside_points_are_dropped(self):
        active = np.ones(64, bool)
        active[0] = False
        projection = Projection(42.0, 12.0)
        grid = grid_around(projection, active)
        x, y = projection.xy(np.array([40.1, 40.1, 39.0]), np.array([10.1, 10.6, 12.0]))
        np.testing.assert_array_equal(grid.index(x, y), [-1, 0, -1])

    def test_cascade_factor_matches_a_simulated_mean(self):
        from elfquake.models.etas_long import cascade_factor
        params = {"K": 0.6, "alpha": 1.0, "c": 0.01, "p": 1.1}
        factor = cascade_factor(params, np.full(5, 2.5), 2.5, 7.0)
        rng, total = np.random.default_rng(3), 0
        levels = np.linspace(0, 7, 20001)
        cdf = etas._omori_cdf(levels, params)
        for _ in range(4000):
            queue = list(rng.uniform(0, 7, 5))
            while queue:
                t = queue.pop()
                total += 1
                u = rng.random(rng.poisson(0.6))
                child = t + np.interp(u[u < cdf[-1]], cdf, levels)
                queue += list(child[child < 7])
        # The formula assumes each generation is spread evenly, so allow 5%.
        self.assertAlmostEqual(factor / (total / 20000), 1, delta=0.05)


if __name__ == "__main__":
    unittest.main()
