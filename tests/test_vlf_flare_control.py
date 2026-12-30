"""Planted flares are found with the right sign and size, and noise is not."""

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from elfquake.features.japan_minutes import reduce_minutes
from elfquake.models import vlf_flare_control as control
from elfquake.normalize.goes_flares import load_flares, sun_elevation


class FlareControlTests(unittest.TestCase):
    def record(self, effect, days=40, seed=5):
        rng = np.random.default_rng(seed)
        size = days * control.DAY
        clock = 5 * np.sin(2 * np.pi * np.arange(size) / control.DAY)
        start = np.sort(rng.choice(size - 300, 30, replace=False)) + 60
        peak, flux = start + 10, 10 ** rng.uniform(-6, -4, 30)
        level = -70 + clock + rng.normal(0, 1, size)
        for s, x in zip(peak, np.log10(flux) + 6):
            level[s - 5:s + 30] += effect * x
        return control.without_clock_pattern(level), start, peak, flux

    def test_planted_response_is_found(self):
        level, start, peak, flux = self.record(-2.0)
        pick = np.ones(30, dtype=bool)
        result = control.evaluate(level, start, peak, flux, pick)
        self.assertLess(result["p_two_sided"], 0.05)
        self.assertAlmostEqual(result["value"], -2.0 * float(np.mean(np.log10(flux) + 6)), delta=0.3)
        dose = control.evaluate(level, start, peak, flux, pick, dose=True)
        self.assertLess(dose["value"], -0.6)
        self.assertLess(dose["p_two_sided"], 0.05)

    def test_noise_gives_no_response(self):
        level, start, peak, flux = self.record(0.0)
        result = control.evaluate(level, start, peak, flux, np.ones(30, dtype=bool))
        self.assertGreater(result["p_two_sided"], 0.05)
        self.assertLess(abs(result["value"]), 0.3)

    def test_grid_averages_duplicates_and_marks_gaps(self):
        first, grid = control.minute_grid(np.array([0, 0, 120]), np.array([1.0, 3.0, 5.0]))
        self.assertEqual((first, len(grid), grid[0], grid[2]), (0, control.DAY, 2.0, 5.0))
        self.assertTrue(np.isnan(grid[1]))

    def test_windows_outside_the_record_or_mostly_missing_are_dropped(self):
        level = np.r_[np.ones(10), np.full(10, np.nan)]
        out = control.window_mean(level, np.array([-1, 0, 8]), np.array([4, 10, 20]))
        self.assertTrue(np.isnan(out[0]) and np.isnan(out[2]))
        self.assertEqual(out[1], 1.0)

    def test_sun_elevation(self):
        noon = max(sun_elevation(datetime(2026, 6, 21, 2, m, tzinfo=timezone.utc), 44.37, 142.27) for m in range(0, 60, 5))
        self.assertAlmostEqual(noon, 90 - 44.37 + 23.44, delta=0.2)

    def test_minute_levels_use_the_median_and_drop_short_minutes(self):
        khz = np.array([4.5, 6.0, 8.0, 16.0])
        power = np.full((150, 4), 1e-8)
        power[:20] = 1.0                                        # strokes in a seventh of the first minute
        seconds = np.r_[np.linspace(0, 59, 140), np.linspace(60, 64, 10)]
        minute, level, top = reduce_minutes(seconds, khz, power)
        self.assertEqual(minute.tolist(), [0, 60])
        np.testing.assert_allclose(level[0], [-80, -80])
        self.assertTrue(np.isnan(level[1]).all())
        self.assertEqual(top.shape, (2, 1))

    def test_swpc_list_is_read_without_metadata_or_incomplete_rows(self):
        row = {"begin_time": "2026-12-30T13:00:00Z", "max_time": "2026-12-30T13:10:00Z", "max_class": "C3.8", "max_xrlong": 3.8e-6}
        with tempfile.TemporaryDirectory() as folder:
            for name, rows in (("a", [row]), ("b", [row, {**row, "max_time": "Unk"}])):
                (Path(folder) / f"swpc_flares_7d_{name}.json").write_text(json.dumps(rows))
            (Path(folder) / "swpc_flares_7d_a.json.metadata.json").write_text('{"url": "x"}')
            flares = load_flares(Path(folder))
        self.assertEqual([(f["flare_class"], f["source"]) for f in flares], [("C3.8", "swpc")])


if __name__ == "__main__":
    unittest.main()
