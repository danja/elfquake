import importlib.util
import unittest
from types import SimpleNamespace

import numpy as np


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("shapely", "matplotlib", "scipy")),
                     "requires the geographic integration dependencies")
class DomainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from elfquake.models import seismic_domains
        cls.d = seismic_domains
        cls.regions = seismic_domains.Regions()

    def test_land_sea_and_neighboring_land(self):
        r = self.regions
        lat = np.array([42.7643, 38.1262, 38.75, 46.25])
        lon = np.array([13.4498, 15.0557, 13.75, 6.25])
        np.testing.assert_array_equal(r.codes(lat, lon), [11, 26, r.n+25, -1])
        self.assertEqual(r.shapes[0].intersection(r.shapes[1]).area, 0)
        self.assertEqual(r.shapes[1].bounds, (6., 35., 19., r.shapes[1].bounds[3]))
        self.assertLessEqual(r.shapes[1].bounds[3], 48.)

    def test_kernel_keeps_missing_mass_outside_both_domains(self):
        r = self.regions
        projection = self.d.etas.Projection(42, 12)
        x, y = projection.xy(np.array([42.7643, 38.75, 46.25]), np.array([13.4498, 13.75, 6.25]))
        mass = self.d.kernel_mass(r, projection, x, y, np.ones(3), np.array([0., 5000.]), np.zeros(2))
        np.testing.assert_array_equal(mass.sum(axis=1), [.5, .5, 0.])
        self.assertEqual(mass[0, 11], .5)
        self.assertEqual(mass[1, r.n + 25], .5)

    def test_lead_excludes_late_triggers_and_future_events(self):
        model = SimpleNamespace(params=dict(K=1., alpha=1., c=.1, p=1.2), m0=1.5)
        times = np.array([1., 1.75, 2., 2.5])
        mass = (np.ones(4), np.eye(4))
        now = self.d.forecast(model, times, np.full(4, 1.5), np.array([2.]), mass)
        early = self.d.forecast(model, times, np.full(4, 1.5), np.array([2.]), mass, 10)
        self.assertEqual(now[0, 0], early[0, 0])
        self.assertGreater(now[0, 1], early[0, 1])
        np.testing.assert_array_equal(early[0, 1:], [1., 1., 1.])
        np.testing.assert_array_equal(now[0, 2:], [1., 1.])

    def test_training_rates_and_daily_targets_use_disjoint_windows(self):
        times = np.array([13., 14., 15., 16., 16.25, 16.5, 17., 18.])
        ids = np.array([0, 0, 1, 0, -1, 0, 1, 1])
        rate, y = self.d.targets(times, ids, np.array([16., 17.]), 16., 3)
        np.testing.assert_array_equal(rate, [.5, .5, .25])
        np.testing.assert_array_equal(y, [[2, 0, 0], [0, 1, 0]])
        same = self.d.summarize(y, rate, np.broadcast_to(rate, y.shape))
        self.assertEqual(same["ci95"], [0., 0.])

    def test_recent_rate_uses_only_week_before_issue(self):
        times = np.array([1.5, 2., 8.5, 8.9, 9.0, 9.5])
        codes = np.array([0, 0, 1, 0, 0, -1])
        rate = np.array([.3, .2])
        result = self.d.recent_rates(times, codes, np.array([9.]), rate, 6)
        np.testing.assert_allclose(result[0], (rate + 1/7)/2)

    def test_interval_resamples_day_differences(self):
        self.assertEqual(self.d.gain_interval(np.ones(28)), [1., 1.])
