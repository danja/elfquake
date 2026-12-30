import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from elfquake.models import etas, seismic_coverage as coverage


@unittest.skipUnless(importlib.util.find_spec("matplotlib"), "requires matplotlib")
class GridTests(unittest.TestCase):
    def test_expansion_preserves_original_indices_and_closes_coastal_gaps(self):
        polygons = coverage.italy_polygons()
        old, new = coverage.grids(polygons)
        self.assertEqual(len(old), 19)
        self.assertEqual(new[:len(old)], old)
        self.assertEqual(len(set(new)), 42)
        lat = np.array([42.7643, 39.265835, 38.1262, 38.0958])
        lon = np.array([13.4498, 16.2995, 15.0557, 14.9557])
        np.testing.assert_array_equal(etas.cell_indices(lat, lon, old) >= 0, [1, 0, 0, 0])
        self.assertTrue((etas.cell_indices(lat, lon, new) >= 0).all())
        self.assertTrue(coverage.inside_land(polygons, lat, lon).all())

    def test_land_filter_excludes_holes_and_counts_shared_boundary_once(self):
        from matplotlib.path import Path as Ring

        def square(x):
            return Ring([(12-x, 42-x), (12+x, 42-x), (12+x, 42+x),
                         (12-x, 42+x), (12-x, 42-x)])

        polygons = [[square(1), square(.1)]]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "events.csv"
            path.write_text("event_time_utc,latitude,longitude,magnitude\n"
                            "2026-10-01T00:00:00Z,42,12,2\n"
                            "2026-10-01T01:00:00Z,42,12.5,2\n"
                            "2026-10-02T00:00:00Z,42,12.5,2\n")
            old = [(42, 12, 1)]
            new = old + [(42, 13, 1)]
            result = coverage.coverage(path, polygons, old, new,
                                       "2026-10-01T00:00:00Z", "2026-10-02T00:00:00Z")
            self.assertEqual(result["query_box"], dict(events=2, original=2, expanded=2))
            self.assertEqual(result["italian_land"], dict(events=1, original=1, expanded=1))


class GroupTests(unittest.TestCase):
    def test_same_cells_have_same_historical_baseline(self):
        catalog = (np.array([1., 1.5, 2., 2.5]), np.full(4, 42),
                   np.array([12., 13., 12., 12.5]), np.full(4, 2.))
        with patch.object(etas, "read_catalog", return_value=catalog), patch.object(etas, "fit_etas") as fit:
            fit.return_value.expected_counts.return_value = np.array([[2., .1]])
            report = etas.catalog_check(
                events_csv=Path("unused"), cells_deg=[(42, 12, 1), (42, 13, 1)],
                magnitude_min=1.5, origin_utc="2026-10-01T00:00:00Z", burn_in_days=1,
                fit_end_utc="2026-10-03T00:00:00Z", test_end_utc="2026-10-04T00:00:00Z",
                original_cells=1)
        groups = report["groups"]
        self.assertEqual(groups["original"]["events"], 2)
        self.assertEqual(groups["additional"]["events"], 0)
        self.assertEqual(groups["original"]["deviance"]["etas"], 0)
        self.assertEqual(groups["additional"]["deviance"]["cell_rate"], 2)

    def test_sensitivity_drops_one_added_cell_at_a_time(self):
        per_cell = dict(events=[100, 8, 3, 5], cell_rate=[3., 6., 1., 2.], etas=[1., 2., 2., 1.])
        result = coverage.sensitivity(per_cell, 1)
        self.assertEqual(result["busiest_index"], 1)
        self.assertEqual(result["remaining_events"], 8)
        self.assertEqual(result["remaining_gain"], 0.)
        self.assertEqual(result["gain_range"], [0., 2.5])
