"""Small-event triggering: no duplicates, no future windows, and planted signal only."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from elfquake.models import etas_dense as dense
from elfquake.models.etas import Projection
from elfquake.models.etas_long import Grid

P = {"mu": 1.0, "K": 0.3, "alpha": 0.9, "c": 0.01, "p": 1.1, "D": 1.0, "q": 1.9, "gamma": 0.7}


class CatalogTests(unittest.TestCase):
    def test_both_formats_load_with_shift_threshold_and_split_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.csv", Path(tmp) / "b.csv"
            a.write_text("id_dd;origin_time;lat;lon;dep;mag;flag\n1;2009-04-06T00:00:00.000;42.3;13.4;8;1.3;1\n"
                         "2;2009-04-07T00:00:00.000;42.3;13.4;8;1.0;1\n")
            head = "year,month,day,hour,minute,second,lat,lon,mw,split\n"
            b.write_text(head + "2016,8,24,1,36,32.5,42.7,13.2,1.6,0\n2016,8,24,1,37,1,42.7,13.2,1.9,1\n"
                         "2016,8,24,1,38,1,42.7,13.2,,0\n")
            first, second = dense.load_dense(a, 0.3), dense.load_dense(b, 0.0)
        self.assertEqual((first.shape[1], second.shape[1]), (1, 1))
        self.assertAlmostEqual(first[3, 0], 1.6)
        self.assertAlmostEqual(first[0, 0], 1436.0)          # 2005-05-01 to 2009-04-06

    def test_events_already_in_the_main_catalog_are_dropped(self):
        t = np.array([1.0, 1.0 + 2 / 86400, 1.0 + 60 / 86400])
        keep = dense.not_recorded_above(t, np.zeros(3), np.array([0.0, 100.0, 0.0]), t[:1], np.zeros(1), np.zeros(1))
        self.assertEqual(keep.tolist(), [False, True, True])


class ForecastTests(unittest.TestCase):
    def test_field_ignores_later_events(self):
        projection = Projection(42.5, 13.0)
        grid = Grid(42, 12.5, 10, 10, 0.1, np.ones(100, dtype=bool), projection)
        t, m = np.array([1.0, 2.0, 5.0]), np.array([2.0, 1.6, 2.2])
        x = y = np.zeros(3)
        both = dense.trigger_field(P, grid, t, x, y, m, np.array([4.0]), 1.0)
        past = dense.trigger_field(P, grid, t[:2], x[:2], y[:2], m[:2], np.array([4.0]), 1.0)
        np.testing.assert_allclose(both, past)
        self.assertGreater(both.sum(), 0)

    def data(self, weight, seed=1):
        rng = np.random.default_rng(seed)
        shape = (120, 60)
        etas, small = rng.gamma(0.3, 0.3, shape), rng.gamma(0.3, 0.5, shape)
        background = np.full(shape, 0.01)
        mean = background + etas + weight * small
        y = rng.poisson(mean * rng.gamma(1.0, 1.0, shape))
        return {"anchors": np.arange(120.0), "observed": y, "background": background, "etas": etas, "small": {"dense": small}}

    def gain(self, data):
        value = []
        for variant in ("dense", "control"):
            mean, shape, _ = dense.rolling_forecast(data, variant, 1.0)
            value.append(dense.cell_log_score(data["observed"], mean, shape[:, None]).sum())
        return (value[0] - value[1]) / data["observed"].sum()

    def test_planted_small_event_signal_is_found_and_noise_is_not(self):
        self.assertGreater(self.gain(self.data(1.0)), 0.05)
        self.assertLess(abs(self.gain(self.data(0.0))), 0.02)

    def test_mixture_keeps_past_totals_and_ignores_open_windows(self):
        data = self.data(1.0)
        data["small"]["ingv_small"] = data["small"]["dense"]
        before, _, path = dense.rolling_mixture(data, "mix_dense", 1.0)
        fixed = dense.rolling_mixture(data, "fixed", 1.0)[0]
        np.testing.assert_allclose(fixed, data["background"] + data["etas"])
        self.assertAlmostEqual(before[60:].sum() / fixed[60:].sum(), 1, delta=0.1)
        self.assertGreater(path[-1][2], 0.2)
        data["observed"] = data["observed"].copy()
        data["observed"][60:] += 50
        np.testing.assert_array_equal(before[:61], dense.rolling_mixture(data, "mix_dense", 1.0)[0][:61])

    def test_forecasts_do_not_use_open_windows(self):
        data = self.data(1.0)
        before = dense.rolling_forecast(data, "dense", 1.0)[0]
        data["observed"] = data["observed"].copy()
        data["observed"][60:] += 50
        after = dense.rolling_forecast(data, "dense", 1.0)[0]
        np.testing.assert_array_equal(before[:61], after[:61])
        self.assertGreater(np.abs(before[61:] - after[61:]).max(), 0)


if __name__ == "__main__":
    unittest.main()
