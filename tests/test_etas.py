"""ETAS baseline (option C1): Omori normalization, fitting and forecasts."""

from __future__ import annotations

import importlib.util
import math
import unittest

import numpy as np

from elfquake.models.etas import OMORI_MAX_DAYS, Projection, _omori_cdf, _omori_partial

HAS_TORCH = importlib.util.find_spec("torch") is not None


class OmoriTests(unittest.TestCase):
    def test_partial_integral_is_continuous_through_p_one(self) -> None:
        near = _omori_partial(10.0, 0.01, 1.0 + 1e-4)
        exact = _omori_partial(10.0, 0.01, 1.0)
        self.assertAlmostEqual(near, exact, delta=1e-2)
        self.assertAlmostEqual(exact, math.log(10.01 / 0.01), places=9)

    def test_cdf_is_bounded_and_monotone(self) -> None:
        params = {"c": 0.01, "p": 0.95}
        values = _omori_cdf(np.array([0.0, 1.0, 30.0, OMORI_MAX_DAYS, 10 * OMORI_MAX_DAYS]), params)
        self.assertAlmostEqual(values[0], 0.0)
        self.assertTrue(np.all(np.diff(values) >= 0))
        self.assertAlmostEqual(values[-1], 1.0)

    def test_projection_makes_cells_rectangles(self) -> None:
        projection = Projection(42.0, 12.0)
        x0, x1, y0, y1 = projection.cell_rectangle(42.0, 12.0, 1.5)
        self.assertAlmostEqual(x0, -x1)
        self.assertAlmostEqual(y1 - y0, 1.5 * 110.57, places=6)


def _synthetic_catalog(clustered: bool, seed: int = 5):
    """Background events over 120 days in one 1.5-degree cell, optionally with
    aftershock bursts after the larger events."""
    rng = np.random.default_rng(seed)
    n = 150
    times = list(rng.uniform(0, 120, n))
    lat = list(42.0 + rng.uniform(-0.7, 0.7, n))
    lon = list(12.0 + rng.uniform(-0.7, 0.7, n))
    mag = list(1.5 + rng.exponential(0.43, n))
    if clustered:
        for i in range(n):
            if mag[i] > 2.3:
                k = rng.poisson(6)
                times += list(times[i] + rng.exponential(0.5, k))
                lat += list(lat[i] + rng.normal(0, 0.02, k))
                lon += list(lon[i] + rng.normal(0, 0.02, k))
                mag += list(1.5 + rng.exponential(0.43, k))
    order = np.argsort(times)
    return (np.array(times)[order], np.array(lat)[order], np.array(lon)[order], np.array(mag)[order])


@unittest.skipUnless(HAS_TORCH, "torch not installed")
class EtasFitTests(unittest.TestCase):
    def _fit(self, clustered):
        from elfquake.models.etas import fit_etas

        t, la, lo, m = _synthetic_catalog(clustered)
        return fit_etas(times=t, latitudes=la, longitudes=lo, magnitudes=m, m0=1.5,
                        fit_start=10.0, fit_end=120.0, projection=Projection(42.0, 12.0),
                        device="cpu", steps=200, declustering_rounds=1)

    def test_new_event_only_changes_later_forecast(self):
        model = self._fit(clustered=True)
        args = dict(anchor_days=[120., 121.], horizon_days=1.,
                    rectangles=[model.projection.cell_rectangle(42., 12., 1.5)])
        original = model.expected_counts(**args)
        t, lat, lon, m = _synthetic_catalog(True)
        history = tuple(np.append(a[t < 120], v)
                        for a, v in zip((t, lat, lon, m), (120., 42., 12., 4.)))
        updated = model.expected_counts(trigger_catalog=history, **args)
        self.assertAlmostEqual(original[0, 0], updated[0, 0])
        self.assertGreater(updated[1, 0], original[1, 0])
        np.testing.assert_array_equal(original, model.expected_counts(**args))

    def test_clustering_raises_the_branching_ratio(self) -> None:
        background = self._fit(clustered=False).summary()["branching_ratio"]
        clustered = self._fit(clustered=True).summary()["branching_ratio"]
        self.assertLess(background, 0.3)
        self.assertGreater(clustered, background + 0.2)

    def test_forecast_mass_matches_background_rate_when_quiet(self) -> None:
        model = self._fit(clustered=False)
        rectangle = model.projection.cell_rectangle(42.0, 12.0, 1.5)
        expected = model.expected_counts(anchor_days=np.array([115.0]), horizon_days=1.0,
                                         rectangles=[rectangle], samples=500)
        observed_rate = 150 / 120.0
        self.assertAlmostEqual(float(expected[0, 0]), observed_rate, delta=0.5 * observed_rate)


if __name__ == "__main__":
    unittest.main()
