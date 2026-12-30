"""Settings from earlier years only, and planted signal only."""

import importlib.util
import unittest

import numpy as np

from elfquake.models import etas_small as small

HAS_TORCH = importlib.util.find_spec("torch") is not None


@unittest.skipUnless(HAS_TORCH, "torch not installed")
class SmallEventTests(unittest.TestCase):
    def data(self, weight):
        rng = np.random.default_rng(3)
        shape = (800, 20)
        ahead, field = rng.gamma(0.4, 0.4, shape), rng.gamma(0.4, 4.0, shape)
        ones = np.ones(shape)
        d = {"anchor": np.arange(800.0), "year": np.repeat([2010, 2011, 2012, 2013], 200), "week_observed": ones,
             "missing_week": ones, "missing_background": 0.02 * ones, "missing_ahead": ahead,
             "missing_cascade": np.ones(800), "fraction": np.full(800, 0.03)}
        d["all"] = rng.poisson(small.blended(d, field, weight, 0.1) * rng.gamma(1.0, 1.0, shape))
        d["large"] = rng.binomial(d["all"], 0.03)
        return d, field

    def test_weight_is_found_when_planted_and_zero_otherwise(self):
        mean, _, chosen = small.forecast_years(*self.data(0.6))
        self.assertTrue(np.isnan(mean[:200]).all())
        self.assertAlmostEqual(chosen[2013][0], 0.6, delta=0.11)
        self.assertAlmostEqual(chosen[2013][1], 0.1, delta=0.01)
        self.assertLessEqual(small.forecast_years(*self.data(0.0))[2][2013][0], 0.1)

    def test_later_years_do_not_change_earlier_forecasts(self):
        d, field = self.data(0.6)
        before = small.forecast_years(d, field)[0]
        d["all"] = d["all"].copy()
        d["all"][400:] += 7
        after = small.forecast_years(d, field)[0]
        np.testing.assert_array_equal(before[200:600], after[200:600])
        self.assertGreater(np.abs(before[600:] - after[600:]).max(), 0)

    def test_blend_without_weight_is_the_corrected_model(self):
        from elfquake.models.etas_sequences import expected
        d, field = self.data(0.0)
        np.testing.assert_allclose(small.blended(d, field, 0.0, 1.0), expected(d, "missing", 1.0))


if __name__ == "__main__":
    unittest.main()
