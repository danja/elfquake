"""Detection curve, unrecorded triggers and adaptive productivity."""

import importlib.util
import unittest

import numpy as np

from elfquake.models import etas_sequences as seq
from elfquake.models.etas import Projection
from test_etas import _synthetic_catalog

HAS_TORCH = importlib.util.find_spec("torch") is not None
CURVE = (2.4, 4.4, 0.85, 0.3)


class DetectionTests(unittest.TestCase):
    def test_recorded_share_matches_numerical_integration(self):
        from scipy.stats import norm
        excess = np.linspace(0, 12, 200001)
        for mu in (1.0, 2.5, 4.0):
            density = CURVE[0] * np.exp(-CURVE[0] * excess) * norm.cdf((2.45 + excess - mu) / CURVE[3])
            self.assertAlmostEqual(float(seq.recorded_share(mu, CURVE, 2.45)),
                                   float(density.sum() * excess[1]), places=3)

    def test_nothing_is_missing_without_a_shock(self):
        count, excess = seq.missing_events(np.array([-np.inf, 3.5]), CURVE)
        self.assertAlmostEqual(count[0], 0, places=9)
        self.assertEqual(excess[0], 0)
        self.assertGreater(count[1], 2)
        self.assertTrue(0 < excess[1] < 1)

    def test_planted_curve_is_recovered(self):
        from scipy.stats import norm
        rng = np.random.default_rng(8)
        t, m = [], []
        for start in np.arange(0, 600, 30.0):
            size = rng.uniform(5, 6.5)
            lag = np.sort(10 ** rng.uniform(-2.5, 1, 1500))
            true = 1.95 + rng.exponential(1 / CURVE[0], 1500)
            seen = rng.random(1500) < norm.cdf((true - (size - CURVE[1] - CURVE[2] * np.log10(lag))) / CURVE[3])
            seen &= true < 5
            t += [start, *(start + lag[seen])]
            m += [size, *true[seen]]
        order = np.argsort(t)
        zero = np.zeros(len(t))
        fitted = seq.fit_detection(np.array(t)[order], zero, zero, np.array(m)[order])
        np.testing.assert_allclose(fitted, CURVE, rtol=0.1)

    def test_threshold_uses_only_earlier_nearby_shocks(self):
        t, x = np.array([0.0, 1.0, 1.0, 2.0]), np.array([0.0, 0.0, 500.0, 0.0])
        out = seq.shock_threshold(t, x, np.zeros(4), np.array([3.0, 6.0, 3.0, 3.0]), CURVE)
        self.assertTrue(np.isinf(out[:3]).all())
        self.assertAlmostEqual(out[3], 6.0 - 4.4)

    def test_overlapping_blackouts_merge(self):
        spans = seq.blackouts(np.array([0.0, 0.01, 50.0]), np.array([6.5, 6.4, 5.0]), CURVE)
        self.assertEqual(len(spans), 2)
        self.assertGreater(spans[0][0], 0)      # the shock itself stays a target


class AdaptiveTests(unittest.TestCase):
    def data(self):
        years = np.array([2009, 2009, 2010, 2010])
        ones = np.ones((4, 2))
        return {"year": years, "all": 6 * ones, "week_observed": 40 * ones, "base_week": 10 * ones,
                "base_background": 0.1 * ones, "base_ahead": 1.5 * ones, "base_cascade": np.ones(4)}

    def test_scale_moves_from_one_to_the_observed_ratio(self):
        data = self.data()
        self.assertAlmostEqual(seq.expected(data, "base")[0, 0], 1.6)
        self.assertAlmostEqual(seq.expected(data, "base", 1e9)[0, 0], 1.6, places=5)
        self.assertAlmostEqual(seq.expected(data, "base", 1e-9)[0, 0], 6.1, places=5)

    def test_shrinkage_ignores_its_own_and_later_years(self):
        data = self.data()
        chosen = seq.choose_shrinkage(data, "base")
        self.assertEqual(chosen[2009], seq.FIRST_SHRINKAGE)
        data["all"] = data["all"].copy()
        data["all"][2:] = 0                     # would favour a large value if 2010 were used
        self.assertEqual(seq.choose_shrinkage(data, "base"), chosen)


@unittest.skipUnless(HAS_TORCH, "torch not installed")
class FitOptionTests(unittest.TestCase):
    def fit(self, **options):
        from elfquake.models.etas_long import fit_etas_sparse
        t, lat, lon, mag = _synthetic_catalog(True)
        return fit_etas_sparse(times=t, latitudes=lat, longitudes=lon, magnitudes=mag, m0=1.5, fit_start=10.0,
                               fit_end=100.0, projection=Projection(42.0, 12.0), device="cpu", adam_steps=100,
                               **options)

    def test_zero_missing_events_change_nothing_and_missing_lower_k(self):
        n = len(_synthetic_catalog(True)[0])
        plain = self.fit()
        same = self.fit(missing=(np.zeros(n), np.zeros(n)))
        self.assertAlmostEqual(plain.log_likelihood, same.log_likelihood, places=6)
        doubled = self.fit(missing=(np.ones(n), np.zeros(n)))
        self.assertLess(doubled.params["K"], plain.params["K"])

    def test_excluding_time_keeps_the_rate(self):
        """Dropping 30 days removes their events and their integral together."""
        plain, cut = self.fit(), self.fit(excluded=[(40.0, 70.0)])
        self.assertGreater(cut.log_likelihood, plain.log_likelihood)
        self.assertAlmostEqual(cut.params["mu"] / plain.params["mu"], 1, delta=0.3)


if __name__ == "__main__":
    unittest.main()
