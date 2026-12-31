"""Deep events trigger by the chosen factor, depths line up with the catalog, and gains are scored fairly."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np

from elfquake.models import etas_depth as depth
from elfquake.models.etas import Projection
from elfquake.models.etas_long import cascade_factor, fit_etas_sparse, load_catalog
from test_etas import _synthetic_catalog

HAS_TORCH = importlib.util.find_spec("torch") is not None
HEADER = "event_id,event_time_utc,latitude,longitude,depth_km,magnitude,event_type\n"


class DepthTests(unittest.TestCase):
    def test_strength_is_scaled_only_for_deep_events(self):
        magnitudes, deep = np.array([2.5, 4.0, 4.0]), np.array([False, True, False])
        missing = np.array([0.5, 2.0, 0.0]), np.array([0.2, 0.3, 0.0])
        for factor in (0.0, 0.3):
            (count, excess), effective = depth.weaken(deep, factor, magnitudes, missing)
            alpha = 1.1
            strength = np.exp(alpha * (magnitudes - 2.5)) + count * np.exp(alpha * excess)
            np.testing.assert_allclose(strength, [1 + 0.5 * np.exp(0.22), factor * np.exp(1.65), np.exp(1.65)], atol=1e-12)
            np.testing.assert_allclose(np.exp(alpha * (effective(alpha) - 2.5)), [1, factor * np.exp(1.65), np.exp(1.65)], atol=1e-12)
        params = {"K": 0.3, "alpha": 1.0, "c": 0.01, "p": 1.1}
        self.assertLess(cascade_factor(params, depth.weaken(deep, 0.0, magnitudes, missing)[1](1.0), 2.5, 7),
                        cascade_factor(params, magnitudes, 2.5, 7))

    def test_depths_follow_the_catalog_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.csv"
            path.write_text(HEADER + "a,2010-01-02T00:00:00Z,42,13,8,3.0,earthquake\nb,2010-01-01T00:00:00Z,39,15,300,4.0,earthquake\n"
                            "c,2010-01-03T00:00:00Z,42,13,0,3.0,explosion\nd,2010-01-04T00:00:00Z,42,13,9,2.0,earthquake\n")
            got = depth.load_depths(path, 2.5, "2005-05-01T00:00:00Z")
            np.testing.assert_array_equal(got[:4], load_catalog(path, magnitude_min=2.5, start_utc="2005-05-01T00:00:00Z"))
            self.assertEqual(got[4].tolist(), [300, 8])

    @unittest.skipUnless(HAS_TORCH, "needs torch")
    def test_the_true_factor_is_more_likely(self):
        # The larger events start bursts in this catalog, so silencing them must fit worse.
        t, lat, lon, mag = _synthetic_catalog(clustered=True)
        deep = mag >= np.sort(mag)[-8]
        none = np.zeros(len(t)), np.zeros(len(t))
        settings = dict(times=t, latitudes=lat, longitudes=lon, magnitudes=mag, m0=1.5, fit_start=5.0, fit_end=120.0,
                        projection=Projection(lat.mean(), lon.mean()), device="cpu", adam_steps=100, declustering_rounds=1)
        count = np.where(deep, -1.0, 0.0), np.where(deep, mag - 1.5, 0.0)
        self.assertGreater(fit_etas_sparse(**settings, missing=none).log_likelihood,
                           fit_etas_sparse(**settings, missing=count).log_likelihood + 5)

    def test_better_forecast_gains_and_windows_must_match(self):
        rng = np.random.default_rng(6)
        days, cells = 120, 5
        truth = np.exp(rng.normal(-1.5, 1, (days, cells)))
        observed = rng.poisson(truth)
        base = {"anchor": np.arange(days, dtype=float), "year": np.repeat([2009, 2010], 60), "all": observed, "large": observed,
                "fraction": np.ones(days), "week_observed": np.zeros((days, cells))}

        def named(key, ahead):
            return {**base, f"{key}_background": 0 * truth + 1e-6, f"{key}_ahead": ahead, f"{key}_week": 0 * truth,
                    f"{key}_cascade": np.ones(days)}
        got = depth.compare_counts("daily", named("depth", truth), named("missing", 0 * truth + truth.mean()))["M2.5+"]
        self.assertGreater(got["interval"][0], 0)
        self.assertEqual(got["years_better"], 2)
        with self.assertRaises(ValueError):
            depth.compare_counts("daily", {**named("depth", truth), "anchor": base["anchor"] + 1}, named("missing", truth))


if __name__ == "__main__":
    unittest.main()
